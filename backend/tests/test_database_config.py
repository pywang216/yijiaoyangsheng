"""数据库配置、MySQL DDL 和独立 SQLite 种子数据测试。"""

import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from database import Base, create_database_engine, initialize_database
from models.knowledge_base import KnowledgeBase
from models.message import Message
from models.user import User
from seed_knowledge import seed_knowledge
from seed_users import seed_users
from set_demo_password import set_demo_password


class NoTablesInspector:
    def has_table(self, name):
        return False


class DatabaseConfigTests(unittest.TestCase):
    def test_unset_url_uses_sqlite_and_enables_foreign_keys(self):
        with patch.dict(os.environ, {}, clear=True):
            default_engine = create_database_engine()
        self.assertEqual(default_engine.url.drivername, "sqlite")
        self.assertEqual(default_engine.url.database, "./messages.db")
        default_engine.dispose()

        with tempfile.TemporaryDirectory() as temp_dir:
            database_file = Path(temp_dir) / "foreign-keys.db"
            test_engine = create_database_engine(f"sqlite:///{database_file}")
            with test_engine.connect() as connection:
                self.assertEqual(connection.scalar(text("PRAGMA foreign_keys")), 1)
            test_engine.dispose()

    def test_mysql_url_uses_pymysql_and_utf8mb4_without_connecting(self):
        with patch.dict(
            os.environ,
            {"DATABASE_URL": "mysql+pymysql://demo:private-test-password@127.0.0.1/demo?charset=latin1"},
        ):
            test_engine = create_database_engine()
        self.assertEqual(test_engine.dialect.name, "mysql")
        self.assertEqual(test_engine.url.drivername, "mysql+pymysql")
        self.assertEqual(test_engine.url.query["charset"], "utf8mb4")
        test_engine.dispose()

    def test_bad_url_does_not_fall_back_or_expose_password(self):
        for value in ("", "not-a-url", "postgresql://demo:private-test-password@localhost/db"):
            with self.subTest(value=value), patch.dict(os.environ, {"DATABASE_URL": value}):
                with self.assertRaises(RuntimeError) as caught:
                    create_database_engine()
                self.assertNotIn("private-test-password", str(caught.exception))

        mysql_engine = create_database_engine(
            "mysql+pymysql://demo:private-test-password@127.0.0.1/demo"
        )
        try:
            with patch("database._prepare_mysql_schema", side_effect=OperationalError(
                "CONNECT", {}, RuntimeError("private-test-password")
            )):
                with self.assertRaisesRegex(RuntimeError, "未回退到 SQLite") as caught:
                    initialize_database(mysql_engine)
            self.assertNotIn("private-test-password", str(caught.exception))
        finally:
            mysql_engine.dispose()

    def test_mysql_compiles_all_v2_tables_and_skips_sqlite_migration(self):
        fake_engine = SimpleNamespace(dialect=SimpleNamespace(name="mysql"))
        with patch("database.inspect", return_value=NoTablesInspector()), patch.object(
            Base.metadata, "create_all"
        ) as create_all, patch("database.migrate_message_v2") as sqlite_migration:
            self.assertIsNone(initialize_database(fake_engine))
            create_all.assert_called_once_with(bind=fake_engine)
            sqlite_migration.assert_not_called()

        self.assertEqual(len(Base.metadata.tables), 10)
        for table in Base.metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=mysql.dialect()))
            self.assertIn("ENGINE=InnoDB", ddl)
            self.assertIn("CHARSET=utf8mb4", ddl)
            self.assertNotIn("VARCHAR NOT NULL", ddl)
        self.assertIn("FOREIGN KEY", str(CreateTable(Base.metadata.tables["messages"]).compile(dialect=mysql.dialect())))
        self.assertIn("uq_class_year_grade_name", str(CreateTable(Base.metadata.tables["classes"]).compile(dialect=mysql.dialect())))
        self.assertIn("uq_teacher_class_subject", str(CreateTable(Base.metadata.tables["teacher_class"]).compile(dialect=mysql.dialect())))
        self.assertIn("valid_user_role", str(CreateTable(Base.metadata.tables["users"]).compile(dialect=mysql.dialect())))

    def test_existing_mysql_table_missing_columns_requires_migration(self):
        class IncompleteInspector:
            def has_table(self, name):
                return name == "messages"

            def get_columns(self, name):
                return [{"name": "id"}]

        fake_engine = SimpleNamespace(dialect=SimpleNamespace(name="mysql"))
        with patch("database.inspect", return_value=IncompleteInspector()), patch.object(
            Base.metadata, "create_all"
        ) as create_all:
            with self.assertRaisesRegex(RuntimeError, "请先执行版本迁移"):
                initialize_database(fake_engine)
            create_all.assert_not_called()

    def test_seeds_are_idempotent_and_preserve_password_and_messages(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_file = Path(temp_dir) / "seed.db"
            test_engine = create_engine(f"sqlite:///{database_file}")
            try:
                with redirect_stdout(StringIO()):
                    seed_users(test_engine)
                    seed_knowledge(test_engine)
                set_demo_password("demo_parent_wang_father", "temporary-test-pass-2026", test_engine)
                with Session(test_engine) as db:
                    before_hash = db.scalar(
                        select(User.password_hash).where(User.username == "demo_parent_wang_father")
                    )
                    record = Message(parent_id="demo", student_name="虚构学生", message="旧消息保留")
                    db.add(record)
                    db.commit()
                    record_id = record.id
                with redirect_stdout(StringIO()):
                    seed_users(test_engine)
                    seed_knowledge(test_engine)
                with Session(test_engine) as db:
                    self.assertEqual(db.scalar(select(User.password_hash).where(
                        User.username == "demo_parent_wang_father"
                    )), before_hash)
                    self.assertEqual(len(db.scalars(select(User)).all()), 8)
                    self.assertEqual(len(db.scalars(select(KnowledgeBase)).all()), 4)
                    self.assertEqual(db.get(Message, record_id).message, "旧消息保留")
            finally:
                test_engine.dispose()

    def test_knowledge_seed_alone_initializes_all_v2_tables(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_file = Path(temp_dir) / "knowledge-only.db"
            test_engine = create_engine(f"sqlite:///{database_file}")
            try:
                with redirect_stdout(StringIO()):
                    seed_knowledge(test_engine)
                    seed_knowledge(test_engine)
                self.assertEqual(len(inspect(test_engine).get_table_names()), 10)
                with Session(test_engine) as db:
                    self.assertEqual(len(db.scalars(select(KnowledgeBase)).all()), 4)
            finally:
                test_engine.dispose()
