import tempfile
import unittest
from pathlib import Path

from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import Base
from models.parent_student import ParentStudent
from models.school_class import SchoolClass
from models.student import Student
from models.teacher_class import TeacherClass
from models.user import User
from seed_users import seed_users


class UserDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        database_file = Path(cls.temp_dir.name) / "users_test.db"
        cls.engine = create_engine(f"sqlite:///{database_file}")
        seed_users(cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        cls.temp_dir.cleanup()

    def test_seed_is_idempotent_and_passwords_are_hashed(self):
        models = (User, SchoolClass, Student, ParentStudent, TeacherClass)
        with Session(self.engine) as db:
            before = [db.scalar(select(func.count()).select_from(model)) for model in models]
            password_hashes = {user.username: user.password_hash for user in db.scalars(select(User))}

        seed_users(self.engine)

        with Session(self.engine) as db:
            after = [db.scalar(select(func.count()).select_from(model)) for model in models]
            self.assertEqual(before, after)
            self.assertEqual(after, [8, 2, 4, 5, 5])
            self.assertEqual(
                password_hashes,
                {user.username: user.password_hash for user in db.scalars(select(User))},
            )
            self.assertEqual(len(set(password_hashes.values())), len(password_hashes))
            for password_hash in password_hashes.values():
                algorithm, iterations, salt, digest = password_hash.split("$")
                self.assertEqual((algorithm, iterations), ("pbkdf2_sha256", "600000"))
                self.assertEqual((len(salt), len(digest)), (32, 64))

    def test_parent_student_is_many_to_many(self):
        with Session(self.engine) as db:
            student = db.scalar(select(Student).where(Student.student_no == "DEMO-30201"))
            father = db.scalar(
                select(User).where(User.username == "demo_parent_wang_father")
            )
            self.assertEqual(len(student.parent_links), 2)
            self.assertEqual(len(father.parent_links), 2)
            self.assertTrue(all(link.parent.role == "parent" for link in student.parent_links))

    def test_teacher_can_teach_multiple_classes(self):
        with Session(self.engine) as db:
            teacher = db.scalar(select(User).where(User.username == "demo_teacher_wang"))
            self.assertEqual(teacher.role, "teacher")
            self.assertEqual(len(teacher.teaching_assignments), 2)
            self.assertEqual(
                {assignment.school_class.name for assignment in teacher.teaching_assignments},
                {"2班", "3班"},
            )

    def test_unique_constraints(self):
        with Session(self.engine) as db:
            db.add(User(username="demo_teacher_wang", password_hash="hash", name="重复", role="teacher"))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

            db.add(SchoolClass(grade=3, name="2班", school_year="2026-2027"))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

            class_id = db.scalar(select(SchoolClass.id).where(SchoolClass.name == "2班"))
            db.add(Student(name="重复学号", class_id=class_id, student_no="DEMO-30201"))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

            parent_id = db.scalar(
                select(User.id).where(User.username == "demo_parent_wang_father")
            )
            student_id = db.scalar(
                select(Student.id).where(Student.student_no == "DEMO-30201")
            )
            db.add(ParentStudent(parent_user_id=parent_id, student_id=student_id, relation="重复"))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

            teacher_id = db.scalar(
                select(User.id).where(User.username == "demo_teacher_wang")
            )
            class_id = db.scalar(select(SchoolClass.id).where(SchoolClass.name == "2班"))
            db.add(TeacherClass(teacher_user_id=teacher_id, class_id=class_id, subject="数学"))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

    def test_optional_student_no_and_user_role_constraint(self):
        with Session(self.engine) as db:
            class_id = db.scalar(select(SchoolClass.id).where(SchoolClass.name == "2班"))
            db.add_all(
                [Student(name="临时甲", class_id=class_id), Student(name="临时乙", class_id=class_id)]
            )
            db.flush()
            db.rollback()

            db.add(User(username="invalid_role", password_hash="hash", name="无效", role="admin"))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

    def test_foreign_keys_and_association_roles(self):
        with self.engine.connect() as connection:
            self.assertEqual(connection.scalar(text("PRAGMA foreign_keys")), 1)

        with Session(self.engine) as db:
            db.add(Student(name="无效班级", class_id=999999))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

            parent_id = db.scalar(
                select(User.id).where(User.username == "demo_parent_wang_father")
            )
            teacher_id = db.scalar(
                select(User.id).where(User.username == "demo_teacher_wang")
            )
            student_id = db.scalar(
                select(Student.id).where(Student.student_no == "DEMO-30201")
            )
            class_id = db.scalar(select(SchoolClass.id).where(SchoolClass.name == "2班"))

            db.add(ParentStudent(parent_user_id=teacher_id, student_id=student_id, relation="家长"))
            with self.assertRaises(ValueError):
                db.flush()
            db.rollback()

            db.add(TeacherClass(teacher_user_id=parent_id, class_id=class_id, subject="数学"))
            with self.assertRaises(ValueError):
                db.flush()
            db.rollback()

            db.add(ParentStudent(parent_user_id=parent_id, student_id=999999, relation="家长"))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

            db.add(TeacherClass(teacher_user_id=teacher_id, class_id=999999, subject="数学"))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()


if __name__ == "__main__":
    unittest.main()
