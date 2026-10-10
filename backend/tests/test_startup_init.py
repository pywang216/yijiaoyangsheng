"""容器启动初始化的独立 SQLite 测试。"""

import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from models.knowledge_base import KnowledgeBase
from models.message import Message
from models.user import User
from config import demo_mode_enabled
from services.password_service import verify_password
from set_demo_password import set_demo_password
from startup_init import initialize_startup_data


class StartupInitializationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_file = Path(self.temp_dir.name) / "startup.db"
        self.engine = create_engine(f"sqlite:///{database_file}")

    def tearDown(self):
        self.engine.dispose()
        self.temp_dir.cleanup()

    def initialize_demo_data(self):
        with redirect_stdout(StringIO()):
            initialize_startup_data(
                self.engine,
                demo_mode=True,
                parent_password="parent-demo-pass-2026",
                teacher_password="teacher-demo-pass-2026",
            )

    def test_non_demo_startup_only_creates_tables(self):
        initialize_startup_data(self.engine, demo_mode=False)

        self.assertEqual(len(inspect(self.engine).get_table_names()), 10)
        with Session(self.engine) as db:
            self.assertEqual(len(db.scalars(select(User)).all()), 0)
            self.assertEqual(len(db.scalars(select(KnowledgeBase)).all()), 0)

    def test_empty_database_demo_startup_creates_data_with_environment_passwords(self):
        self.initialize_demo_data()

        with Session(self.engine) as db:
            parent_hash = db.scalar(
                select(User.password_hash).where(User.username == "demo_parent_wang_father")
            )
            teacher_hash = db.scalar(
                select(User.password_hash).where(User.username == "demo_teacher_wang")
            )
            self.assertEqual(len(db.scalars(select(User)).all()), 8)
            self.assertEqual(len(db.scalars(select(KnowledgeBase)).all()), 4)
            self.assertTrue(verify_password("parent-demo-pass-2026", parent_hash))
            self.assertTrue(verify_password("teacher-demo-pass-2026", teacher_hash))

    def test_repeated_demo_startup_is_idempotent_and_preserves_changed_password(self):
        self.initialize_demo_data()
        set_demo_password(
            "demo_parent_wang_father", "changed-demo-password-2026", self.engine
        )
        with Session(self.engine) as db:
            record = Message(parent_id="demo", student_name="虚构学生", message="保留的消息")
            db.add(record)
            db.commit()
            record_id = record.id

        self.initialize_demo_data()

        with Session(self.engine) as db:
            parent_hash = db.scalar(
                select(User.password_hash).where(User.username == "demo_parent_wang_father")
            )
            self.assertTrue(verify_password("changed-demo-password-2026", parent_hash))
            self.assertEqual(len(db.scalars(select(User)).all()), 8)
            self.assertEqual(len(db.scalars(select(KnowledgeBase)).all()), 4)
            self.assertEqual(db.get(Message, record_id).message, "保留的消息")

    def test_demo_mode_requires_both_passwords(self):
        with self.assertRaisesRegex(RuntimeError, "DEMO_PARENT_PASSWORD"):
            initialize_startup_data(
                self.engine,
                demo_mode=True,
                parent_password=None,
                teacher_password="teacher-demo-pass-2026",
            )

    def test_demo_mode_is_disabled_unless_explicitly_true(self):
        for value in (None, "", "false", "TRUE ", "1"):
            with self.subTest(value=value):
                environment = {} if value is None else {"DEMO_MODE": value}
                with patch.dict("os.environ", environment, clear=True):
                    self.assertEqual(demo_mode_enabled(), value == "TRUE ")


if __name__ == "__main__":
    unittest.main()
