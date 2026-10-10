"""认证接口使用独立临时 SQLite 数据库，不连接 messages.db。"""

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from database import Base, get_db
from models.parent_student import ParentStudent  # noqa: F401 - 注册关系模型
from models.school_class import SchoolClass  # noqa: F401 - 注册关系模型
from models.student import Student  # noqa: F401 - 注册关系模型
from models.teacher_class import TeacherClass  # noqa: F401 - 注册关系模型
from models.user import User
from routers.auth import router as auth_router
from seed_users import seed_users
from services.password_service import hash_password, verify_password
from set_demo_password import set_demo_password

TEST_SECRET = "test-only-secret-for-auth-endpoint-tests-32-bytes"
PARENT_USERNAME = "demo_parent_wang_father"
TEACHER_USERNAME = "demo_teacher_wang"
PARENT_PASSWORD = "parent-test-password"
TEACHER_PASSWORD = "teacher-test-password"


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_file = Path(self.temp_dir.name) / "auth_test.db"
        self.engine = create_engine(
            f"sqlite:///{database_file}", connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(bind=self.engine)
        with Session(self.engine) as db:
            db.add_all(
                [
                    User(
                        username=PARENT_USERNAME,
                        password_hash=hash_password(PARENT_PASSWORD),
                        name="演示家长",
                        role="parent",
                    ),
                    User(
                        username=TEACHER_USERNAME,
                        password_hash=hash_password(TEACHER_PASSWORD),
                        name="演示教师",
                        role="teacher",
                    ),
                ]
            )
            db.commit()
        self.env_patch = patch.dict(os.environ, {"JWT_SECRET_KEY": TEST_SECRET})
        self.env_patch.start()

        app = FastAPI()
        app.include_router(auth_router)

        def test_get_db():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = test_get_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.env_patch.stop()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _login(self, username=PARENT_USERNAME, password=PARENT_PASSWORD):
        return self.client.post("/auth/login", json={"username": username, "password": password})

    def _me(self, token):
        return self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    def test_login_and_current_roles_are_from_database(self):
        for username, password, role in (
            (PARENT_USERNAME, PARENT_PASSWORD, "parent"),
            (TEACHER_USERNAME, TEACHER_PASSWORD, "teacher"),
        ):
            with self.subTest(role=role):
                response = self._login(username, password)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["token_type"], "bearer")
                self.assertEqual(response.json()["expires_in"], 3600)
                token = response.json()["access_token"]
                claims = jwt.decode(token, TEST_SECRET, algorithms=["HS256"])
                self.assertIn("sub", claims)
                self.assertIn("exp", claims)
                self.assertNotIn("role", claims)
                current = self._me(token)
                self.assertEqual(current.status_code, 200)
                self.assertEqual(current.json()["role"], role)
                self.assertEqual(current.json()["username"], username)
                self.assertEqual(current.json()["id"], int(claims["sub"]))

    def test_login_rejects_wrong_password_and_unknown_account(self):
        for username, password in (
            (PARENT_USERNAME, "wrong-password"),
            ("missing-demo-account", PARENT_PASSWORD),
        ):
            with self.subTest(username=username):
                self.assertEqual(self._login(username, password).status_code, 401)

    def test_disabled_user_cannot_login_or_reuse_old_token(self):
        token = self._login().json()["access_token"]
        with Session(self.engine) as db:
            user = db.scalar(select(User).where(User.username == PARENT_USERNAME))
            user.is_active = False
            db.commit()
        self.assertEqual(self._login().status_code, 401)
        self.assertEqual(self._me(token).status_code, 401)

    def test_invalid_expired_and_incomplete_tokens_are_rejected(self):
        user_id = jwt.decode(
            self._login().json()["access_token"], TEST_SECRET, algorithms=["HS256"]
        )["sub"]
        past = datetime.now(timezone.utc) - timedelta(minutes=2)
        expired = jwt.encode(
            {"sub": user_id, "iat": past, "exp": past + timedelta(minutes=1)},
            TEST_SECRET,
            algorithm="HS256",
        )
        missing_exp = jwt.encode({"sub": user_id, "iat": past}, TEST_SECRET, algorithm="HS256")
        forged = jwt.encode(
            {"sub": user_id, "iat": past, "exp": past + timedelta(hours=2)},
            "different-test-signing-key-with-32-plus-bytes",
            algorithm="HS256",
        )
        for token in ("not-a-jwt", expired, missing_exp, forged):
            with self.subTest(token=token[:12]):
                self.assertEqual(self._me(token).status_code, 401)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)

    def test_signed_role_claim_cannot_override_database(self):
        claims = jwt.decode(
            self._login().json()["access_token"], TEST_SECRET, algorithms=["HS256"]
        )
        claims["role"] = "teacher"
        token = jwt.encode(claims, TEST_SECRET, algorithm="HS256")
        self.assertEqual(self._me(token).json()["role"], "parent")

    def test_missing_secret_does_not_fall_back_to_public_default(self):
        token = self._login().json()["access_token"]
        with patch.dict(os.environ, {"JWT_SECRET_KEY": ""}):
            self.assertEqual(self._login().status_code, 503)
            self.assertEqual(self._me(token).status_code, 503)
        with patch.dict(os.environ, {"JWT_SECRET_KEY": "too-short"}):
            self.assertEqual(self._login().status_code, 503)

    def test_interactive_password_update_format_survives_seed(self):
        replacement = "replacement-password-2026"
        set_demo_password(PARENT_USERNAME, replacement, self.engine)
        with Session(self.engine) as db:
            stored_hash = db.scalar(
                select(User.password_hash).where(User.username == PARENT_USERNAME)
            )
        self.assertTrue(verify_password(replacement, stored_hash))
        self.assertFalse(verify_password(PARENT_PASSWORD, stored_hash))
        seed_users(self.engine)
        with Session(self.engine) as db:
            self.assertEqual(
                db.scalar(select(User.password_hash).where(User.username == PARENT_USERNAME)),
                stored_hash,
            )
        self.assertEqual(self._login(password=replacement).status_code, 200)
        self.assertEqual(self._login().status_code, 401)


if __name__ == "__main__":
    unittest.main()
