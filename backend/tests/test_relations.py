"""班级关系接口使用临时数据库，并通过真实 HTTP 请求测试权限。"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from database import get_db
from models.student import Student
from routers.auth import router as auth_router
from routers.relations import parent_router, teacher_router
from seed_users import seed_users
from set_demo_password import set_demo_password

TEST_SECRET = "test-only-secret-for-relations-tests-32-bytes"
TEST_PASSWORD = "demo-test-password-2026"


class RelationApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        database_file = Path(cls.temp_dir.name) / "relations_test.db"
        cls.engine = create_engine(
            f"sqlite:///{database_file}", connect_args={"check_same_thread": False}
        )
        seed_users(cls.engine)
        for username in (
            "demo_parent_wang_father",
            "demo_parent_li",
            "demo_teacher_wang",
            "demo_teacher_li",
        ):
            set_demo_password(username, TEST_PASSWORD, cls.engine)

        cls.env_patch = patch.dict(os.environ, {"JWT_SECRET_KEY": TEST_SECRET})
        cls.env_patch.start()
        app = FastAPI()
        app.include_router(auth_router)
        app.include_router(parent_router)
        app.include_router(teacher_router)

        def test_get_db():
            with Session(cls.engine) as db:
                yield db

        app.dependency_overrides[get_db] = test_get_db
        cls.client = TestClient(app)
        cls.parent_headers = cls._login_headers("demo_parent_wang_father")
        cls.other_parent_headers = cls._login_headers("demo_parent_li")
        cls.teacher_headers = cls._login_headers("demo_teacher_wang")
        cls.li_teacher_headers = cls._login_headers("demo_teacher_li")

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.env_patch.stop()
        cls.engine.dispose()
        cls.temp_dir.cleanup()

    @classmethod
    def _login_headers(cls, username):
        response = cls.client.post(
            "/auth/login", json={"username": username, "password": TEST_PASSWORD}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    @classmethod
    def _student_id(cls, student_no):
        with Session(cls.engine) as db:
            return db.scalar(select(Student.id).where(Student.student_no == student_no))

    def test_parent_lists_all_bound_students_and_classes(self):
        response = self.client.get("/parent/students", headers=self.parent_headers)
        self.assertEqual(response.status_code, 200)
        students = response.json()
        self.assertEqual({item["name"] for item in students}, {"王强", "王小禾"})
        self.assertEqual(
            {item["name"]: item["class_info"]["name"] for item in students},
            {"王强": "2班", "王小禾": "3班"},
        )
        self.assertTrue(all(item["class_info"]["grade"] == 3 for item in students))
        self.assertTrue(all(item["relation"] == "父亲" for item in students))

    def test_parent_sees_only_teachers_of_bound_students_class(self):
        wang_id = self._student_id("DEMO-30201")
        response = self.client.get(
            f"/parent/students/{wang_id}/teachers", headers=self.parent_headers
        )
        self.assertEqual(response.status_code, 200)
        teachers = response.json()
        self.assertEqual(len(teachers), 3)
        self.assertEqual(
            {item["name"] for item in teachers},
            {"李老师（演示）", "王老师（演示）", "赵老师（演示）"},
        )
        self.assertEqual({item["subject"] for item in teachers}, {"语文", "数学", "英语"})
        self.assertTrue(all(isinstance(item["teacher_id"], int) for item in teachers))
        self.assertEqual(sum(item["is_head_teacher"] for item in teachers), 1)

        xiaohe_id = self._student_id("DEMO-30301")
        other_class = self.client.get(
            f"/parent/students/{xiaohe_id}/teachers", headers=self.parent_headers
        )
        self.assertEqual(other_class.status_code, 200)
        self.assertEqual(
            {item["name"] for item in other_class.json()},
            {"王老师（演示）", "陈老师（演示）"},
        )

    def test_teacher_lists_both_assigned_classes(self):
        response = self.client.get("/teacher/classes", headers=self.teacher_headers)
        self.assertEqual(response.status_code, 200)
        assignments = response.json()
        self.assertEqual(len(assignments), 2)
        self.assertEqual(
            {item["class_info"]["name"] for item in assignments}, {"2班", "3班"}
        )
        self.assertTrue(all(item["subject"] == "数学" for item in assignments))
        self.assertTrue(all(item["is_head_teacher"] is False for item in assignments))

    def test_second_family_and_chinese_teacher_have_their_own_relations(self):
        parent_response = self.client.get(
            "/parent/students", headers=self.other_parent_headers
        )
        self.assertEqual(parent_response.status_code, 200)
        self.assertEqual(
            [
                (item["name"], item["relation"], item["class_info"]["name"])
                for item in parent_response.json()
            ],
            [("李明", "家长", "2班")],
        )

        teacher_response = self.client.get(
            "/teacher/classes", headers=self.li_teacher_headers
        )
        self.assertEqual(teacher_response.status_code, 200)
        self.assertEqual(
            [
                (item["class_info"]["name"], item["subject"], item["is_head_teacher"])
                for item in teacher_response.json()
            ],
            [("2班", "语文", True)],
        )

    def test_parent_cannot_query_unbound_student_even_in_same_class(self):
        li_id = self._student_id("DEMO-30202")
        response = self.client.get(
            f"/parent/students/{li_id}/teachers", headers=self.parent_headers
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.client.get(
                f"/parent/students/{li_id}/teachers", headers=self.other_parent_headers
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                "/parent/students/999999/teachers", headers=self.parent_headers
            ).status_code,
            403,
        )

    def test_cross_role_access_is_forbidden(self):
        wang_id = self._student_id("DEMO-30201")
        for path, headers in (
            ("/parent/students", self.teacher_headers),
            (f"/parent/students/{wang_id}/teachers", self.teacher_headers),
            ("/teacher/classes", self.parent_headers),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path, headers=headers).status_code, 403)

    def test_missing_and_invalid_tokens_are_rejected_on_all_routes(self):
        wang_id = self._student_id("DEMO-30201")
        for path in (
            "/parent/students",
            f"/parent/students/{wang_id}/teachers",
            "/teacher/classes",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)
                self.assertEqual(
                    self.client.get(
                        path, headers={"Authorization": "Bearer invalid-token"}
                    ).status_code,
                    401,
                )


if __name__ == "__main__":
    unittest.main()
