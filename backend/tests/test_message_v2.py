"""V2 定向留言、旧数据迁移与权限测试；不连接实际 messages.db。"""

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from database import get_db, initialize_database
from models.ai_result import AIResult
from models.auto_reply import AutoReply
from models.knowledge_base import KnowledgeBase
from models.message import Message
from models.parent_student import ParentStudent  # noqa: F401 - 注册关系模型
from models.reply import Reply
from models.school_class import SchoolClass  # noqa: F401 - 注册关系模型
from models.student import Student
from models.teacher_class import TeacherClass  # noqa: F401 - 注册关系模型
from models.user import User
from routers.auth import router as auth_router
from routers.message import get_legacy_message_router
from routers.message_v2 import router as message_v2_router
from seed_users import seed_users
from set_demo_password import set_demo_password

TEST_SECRET = "test-only-secret-for-message-v2-tests-32-bytes"
TEST_PASSWORD = "demo-test-password-2026"


class MessageMigrationTests(unittest.TestCase):
    def test_old_messages_and_ai_survive_idempotent_migration_with_backup(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_file = Path(temp_dir) / "legacy.db"
            engine = create_engine(f"sqlite:///{database_file}")
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "CREATE TABLE messages (id INTEGER PRIMARY KEY, parent_id VARCHAR NOT NULL, "
                        "student_name VARCHAR NOT NULL, message VARCHAR NOT NULL, "
                        "status VARCHAR NOT NULL, create_time DATETIME NOT NULL)"
                    )
                )
                connection.execute(
                    text(
                        "INSERT INTO messages VALUES "
                        "(7, '001', '旧学生', '旧消息仍在', 'pending', '2026-10-01 10:00:00')"
                    )
                )
            # create_all 只补其他表，不能给已存在的 messages 表加字段。
            from database import Base

            Base.metadata.create_all(bind=engine)
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO ai_results "
                        "(message_id, type, priority, need_teacher, emotion, summary, create_time) "
                        "VALUES (7, 'general', 'medium', 1, 'normal', '旧摘要', "
                        "'2026-10-01 10:00:00')"
                    )
                )

            backup_path = initialize_database(engine)
            self.assertIsNotNone(backup_path)
            self.assertTrue(backup_path.exists())
            self.assertEqual(initialize_database(engine), None)
            self.assertEqual(len(list(Path(temp_dir).glob("legacy.pre-v2-*.db"))), 1)

            columns = {item["name"] for item in inspect(engine).get_columns("messages")}
            self.assertTrue(
                {"sender_user_id", "student_id", "class_id", "recipient_teacher_id"}
                <= columns
            )
            with engine.connect() as connection:
                self.assertEqual(
                    connection.execute(
                        text("SELECT parent_id, message, sender_user_id FROM messages WHERE id=7")
                    ).one(),
                    ("001", "旧消息仍在", None),
                )
                self.assertEqual(connection.scalar(text("SELECT summary FROM ai_results")), "旧摘要")
                foreign_keys = connection.execute(text("PRAGMA foreign_key_list(messages)"))
                self.assertEqual(len(foreign_keys.all()), 4)
            with closing(sqlite3.connect(backup_path)) as backup:
                self.assertEqual(backup.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(backup.execute("SELECT message FROM messages").fetchone()[0], "旧消息仍在")
                self.assertNotIn(
                    "sender_user_id",
                    {item[1] for item in backup.execute("PRAGMA table_info(messages)")},
                )
            engine.dispose()


class DirectedMessageApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.template_file = Path(cls.temp_dir.name) / "template.db"
        template_engine = create_engine(f"sqlite:///{cls.template_file}")
        initialize_database(template_engine)
        seed_users(template_engine)
        for username in (
            "demo_parent_wang_father",
            "demo_parent_li",
            "demo_teacher_wang",
            "demo_teacher_li",
            "demo_teacher_chen",
        ):
            set_demo_password(username, TEST_PASSWORD, template_engine)
        with Session(template_engine) as db:
            db.add(
                KnowledgeBase(
                    title="9月30日几点到校",
                    content="学生请于7:30前到校。",
                    date=date(2026, 9, 30),
                )
            )
            db.commit()
        template_engine.dispose()

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def setUp(self):
        self.database_file = Path(self.temp_dir.name) / f"test-{self.id().split('.')[-1]}.db"
        with closing(sqlite3.connect(self.template_file)) as source, closing(
            sqlite3.connect(self.database_file)
        ) as target:
            source.backup(target)
        self.engine = create_engine(
            f"sqlite:///{self.database_file}", connect_args={"check_same_thread": False}
        )
        self.env_patch = patch.dict(
            os.environ,
            {"JWT_SECRET_KEY": TEST_SECRET, "ENABLE_LEGACY_MESSAGE_API": "true"},
        )
        self.env_patch.start()
        self.ai_patch = patch(
            "services.message_service.analyze_message", side_effect=self._fake_ai
        )
        self.ai_patch.start()
        app = FastAPI()
        app.include_router(auth_router)
        app.include_router(get_legacy_message_router())
        app.include_router(message_v2_router)

        def test_get_db():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = test_get_db
        self.client = TestClient(app)
        self.father_headers = self._login("demo_parent_wang_father")
        self.li_parent_headers = self._login("demo_parent_li")
        self.wang_teacher_headers = self._login("demo_teacher_wang")
        self.li_teacher_headers = self._login("demo_teacher_li")
        self.chen_teacher_headers = self._login("demo_teacher_chen")

    def tearDown(self):
        self.client.close()
        self.ai_patch.stop()
        self.env_patch.stop()
        self.engine.dispose()

    @staticmethod
    def _fake_ai(message):
        if "几点" in message:
            return {
                "type": "public_info", "priority": "low", "need_teacher": False,
                "emotion": "normal", "summary": "家长咨询到校时间。",
            }
        if "请假" in message:
            return {
                "type": "leave_request", "priority": "medium", "need_teacher": True,
                "emotion": "normal", "summary": "家长提出请假申请。",
            }
        return {
            "type": "teacher_feedback", "priority": "medium", "need_teacher": True,
            "emotion": "normal", "summary": "家长希望教师反馈学生情况。",
        }

    def _login(self, username):
        response = self.client.post(
            "/auth/login", json={"username": username, "password": TEST_PASSWORD}
        )
        self.assertEqual(response.status_code, 200)
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def _id(self, model, field, value):
        with Session(self.engine) as db:
            return db.scalar(select(model.id).where(field == value))

    def _send(self, student_no="DEMO-30201", teacher_name="demo_teacher_wang", message="请关注数学学习情况", headers=None):
        return self.client.post(
            "/v2/messages",
            headers=headers or self.father_headers,
            json={
                "student_id": self._id(Student, Student.student_no, student_no),
                "recipient_teacher_id": self._id(User, User.username, teacher_name),
                "message": message,
            },
        )

    def test_valid_send_persists_direction_and_ai_result(self):
        response = self._send()
        self.assertEqual(response.status_code, 200)
        item = response.json()
        self.assertEqual(item["student_name"], "王强")
        self.assertEqual(item["class_name"], "2班")
        self.assertEqual(item["recipient_teacher_name"], "王老师（演示）")
        self.assertEqual((item["priority"], item["emotion"]), ("medium", "normal"))
        self.assertTrue(item["need_teacher"])
        with Session(self.engine) as db:
            record = db.get(Message, item["id"])
            self.assertEqual(record.sender_user_id, self._id(User, User.username, "demo_parent_wang_father"))
            self.assertEqual(record.student_id, item["student_id"])
            self.assertEqual(record.class_id, item["class_id"])
            self.assertEqual(record.recipient_teacher_id, item["recipient_teacher_id"])
            self.assertIsNotNone(db.scalar(select(AIResult).where(AIResult.message_id == record.id)))

    def test_invalid_student_or_teacher_is_rejected_without_new_message(self):
        self.assertEqual(self._send(teacher_name="demo_teacher_chen").status_code, 403)
        self.assertEqual(self._send(student_no="DEMO-30202").status_code, 403)
        self.assertEqual(self._send(headers=self.wang_teacher_headers).status_code, 403)
        with Session(self.engine) as db:
            self.assertEqual(len(db.scalars(select(Message)).all()), 0)

    def test_client_cannot_supply_sender_or_class_identity(self):
        response = self.client.post(
            "/v2/messages",
            headers=self.father_headers,
            json={
                "student_id": self._id(Student, Student.student_no, "DEMO-30201"),
                "recipient_teacher_id": self._id(User, User.username, "demo_teacher_wang"),
                "message": "请关注数学学习情况",
                "sender_user_id": self._id(User, User.username, "demo_parent_li"),
                "class_id": 999999,
            },
        )
        self.assertEqual(response.status_code, 422)
        with Session(self.engine) as db:
            self.assertEqual(len(db.scalars(select(Message)).all()), 0)

    def test_teacher_two_classes_filter_and_other_teacher_isolation(self):
        first = self._send()
        second = self._send(student_no="DEMO-30301")
        third = self._send(teacher_name="demo_teacher_li")
        self.assertEqual([r.status_code for r in (first, second, third)], [200, 200, 200])
        wang_items = self.client.get(
            "/v2/teacher/messages", headers=self.wang_teacher_headers
        ).json()
        self.assertEqual({item["id"] for item in wang_items}, {first.json()["id"], second.json()["id"]})
        self.assertEqual({item["class_name"] for item in wang_items}, {"2班", "3班"})
        class_id = first.json()["class_id"]
        filtered = self.client.get(
            f"/v2/teacher/messages?class_id={class_id}", headers=self.wang_teacher_headers
        ).json()
        self.assertEqual([item["id"] for item in filtered], [first.json()["id"]])
        li_items = self.client.get(
            "/v2/teacher/messages", headers=self.li_teacher_headers
        ).json()
        self.assertEqual([item["id"] for item in li_items], [third.json()["id"]])
        self.assertEqual(
            self.client.get(
                f"/v2/teacher/messages?class_id={class_id}",
                headers=self.chen_teacher_headers,
            ).json(),
            [],
        )

    def test_other_teacher_cannot_read_update_or_reply(self):
        message_id = self._send().json()["id"]
        self.assertEqual(
            self.client.get(f"/v2/messages/{message_id}", headers=self.li_teacher_headers).status_code,
            404,
        )
        self.assertEqual(
            self.client.put(
                f"/v2/messages/{message_id}/status",
                headers=self.li_teacher_headers,
                json={"status": "approved"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f"/v2/messages/{message_id}/reply",
                headers=self.li_teacher_headers,
                json={"content": "越权回复"},
            ).status_code,
            404,
        )
        with Session(self.engine) as db:
            self.assertEqual(db.get(Message, message_id).status, "pending")
            self.assertEqual(len(db.scalars(select(Reply)).all()), 0)

    def test_parent_and_teacher_cannot_use_each_others_operations(self):
        message_id = self._send().json()["id"]
        self.assertEqual(
            self.client.get("/v2/parent/messages", headers=self.wang_teacher_headers).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/v2/teacher/messages", headers=self.father_headers).status_code,
            403,
        )
        self.assertEqual(
            self.client.put(
                f"/v2/messages/{message_id}/status",
                headers=self.father_headers,
                json={"status": "approved"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/v2/messages/{message_id}/reply",
                headers=self.father_headers,
                json={"content": "冒充教师"},
            ).status_code,
            403,
        )

    def test_parent_can_see_own_message_and_teacher_reply_only(self):
        own_id = self._send().json()["id"]
        other_id = self._send(
            student_no="DEMO-30202", teacher_name="demo_teacher_li",
            headers=self.li_parent_headers,
        ).json()["id"]
        father_list = self.client.get(
            "/v2/parent/messages", headers=self.father_headers
        ).json()
        self.assertEqual([item["id"] for item in father_list], [own_id])
        li_list = self.client.get(
            "/v2/parent/messages", headers=self.li_parent_headers
        ).json()
        self.assertEqual([item["id"] for item in li_list], [other_id])
        self.assertEqual(
            self.client.get(f"/v2/messages/{other_id}", headers=self.father_headers).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/v2/messages/{own_id}", headers=self.li_parent_headers).status_code,
            404,
        )
        reply = self.client.post(
            f"/v2/messages/{own_id}/reply",
            headers=self.wang_teacher_headers,
            json={"content": "已了解，会关注课堂情况。"},
        )
        self.assertEqual(reply.status_code, 200)
        detail = self.client.get(
            f"/v2/messages/{own_id}", headers=self.father_headers
        ).json()
        self.assertEqual(detail["message"]["status"], "processed")
        self.assertEqual(detail["replies"][0]["content"], "已了解，会关注课堂情况。")
        self.assertEqual(detail["ai_result"]["type"], "teacher_feedback")

    def test_auto_reply_time_fuse_and_status_rules_are_shared(self):
        public = self._send(message="老师，9月30日几点到校？").json()
        self.assertEqual(public["status"], "processed")
        public_detail = self.client.get(
            f"/v2/messages/{public['id']}", headers=self.father_headers
        ).json()
        self.assertEqual(public_detail["ai_result"]["type"], "public_info")
        self.assertFalse(public_detail["ai_result"]["need_teacher"])
        self.assertEqual(public_detail["auto_reply"]["content"], "学生请于7:30前到校。")

        with patch("services.message_service.is_working_time", return_value=False):
            pending = self._send(message="孩子今天请假").json()
            unmatched = self._send(message="明天几点集合？").json()
        pending_detail = self.client.get(
            f"/v2/messages/{pending['id']}", headers=self.father_headers
        ).json()
        self.assertEqual(pending["status"], "pending")
        self.assertEqual(pending_detail["auto_reply"]["content"], "已记录，将在工作时间处理。")
        unmatched_detail = self.client.get(
            f"/v2/messages/{unmatched['id']}", headers=self.father_headers
        ).json()
        self.assertEqual(unmatched["status"], "pending")
        self.assertTrue(unmatched_detail["ai_result"]["need_teacher"])
        self.assertEqual(
            unmatched_detail["auto_reply"]["content"],
            "您的问题已记录，将在教师工作时间提醒处理。",
        )

        for target_status in ("approved", "rejected", "waiting_parent"):
            record_id = self._send(message=f"请处理{target_status}").json()["id"]
            updated = self.client.put(
                f"/v2/messages/{record_id}/status",
                headers=self.wang_teacher_headers,
                json={"status": target_status},
            )
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["status"], target_status)
            self.client.post(
                f"/v2/messages/{record_id}/reply",
                headers=self.wang_teacher_headers,
                json={"content": "已回复"},
            )
            self.assertEqual(
                self.client.get(
                    f"/v2/messages/{record_id}", headers=self.father_headers
                ).json()["message"]["status"],
                target_status,
            )
        self.assertEqual(
            self.client.put(
                f"/v2/messages/{pending['id']}/status",
                headers=self.wang_teacher_headers,
                json={"status": "processed"},
            ).status_code,
            422,
        )

    def test_legacy_endpoints_remain_compatible_but_not_v2_authorized(self):
        response = self.client.post(
            "/message/send",
            json={"parent_id": "001", "student_name": "旧学生", "message": "请关注学习"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "success")
        legacy_id = response.json()["message_id"]
        self.assertEqual(
            self.client.get(f"/message/{legacy_id}/detail").status_code, 200
        )
        self.assertEqual(
            self.client.get(f"/v2/messages/{legacy_id}", headers=self.father_headers).status_code,
            404,
        )
        self.assertEqual(
            self.client.get("/v2/parent/messages", headers=self.father_headers).json(), []
        )
        self.assertEqual(
            self.client.put(
                f"/message/{legacy_id}/status", json={"status": "approved"}
            ).status_code,
            200,
        )

    def test_all_six_routes_reject_missing_invalid_and_expired_tokens(self):
        message_id = self._send().json()["id"]
        past = datetime.now(timezone.utc) - timedelta(hours=2)
        expired = jwt.encode(
            {"sub": "1", "iat": past, "exp": past + timedelta(hours=1)},
            TEST_SECRET,
            algorithm="HS256",
        )
        cases = (
            ("post", "/v2/messages", {"json": {"student_id": 1, "recipient_teacher_id": 1, "message": "test"}}),
            ("get", "/v2/parent/messages", {}),
            ("get", "/v2/teacher/messages", {}),
            ("get", f"/v2/messages/{message_id}", {}),
            ("put", f"/v2/messages/{message_id}/status", {"json": {"status": "approved"}}),
            ("post", f"/v2/messages/{message_id}/reply", {"json": {"content": "test"}}),
        )
        for method, path, kwargs in cases:
            for headers in (
                {},
                {"Authorization": "Bearer invalid-token"},
                {"Authorization": f"Bearer {expired}"},
            ):
                with self.subTest(method=method, path=path, headers=headers):
                    response = getattr(self.client, method)(path, headers=headers, **kwargs)
                    self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
