"""初始化完全虚构的用户、班级、学生与任教关系演示数据。"""

import secrets

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from database import engine, initialize_database
from models.parent_student import ParentStudent
from models.school_class import SchoolClass
from models.student import Student
from models.teacher_class import TeacherClass
from models.user import User
from services.password_service import hash_password

SCHOOL_YEAR = "2026-2027"
DEMO_USERS = [
    ("demo_parent_wang_father", "王强父亲（演示）", "parent"),
    ("demo_parent_wang_mother", "王强母亲（演示）", "parent"),
    ("demo_parent_li", "李明家长（演示）", "parent"),
    ("demo_parent_chen", "陈小雨家长（演示）", "parent"),
    ("demo_teacher_li", "李老师（演示）", "teacher"),
    ("demo_teacher_wang", "王老师（演示）", "teacher"),
    ("demo_teacher_chen", "陈老师（演示）", "teacher"),
    ("demo_teacher_zhao", "赵老师（演示）", "teacher"),
]
DEMO_STUDENTS = [
    ("王强", "2班", "DEMO-30201"),
    ("李明", "2班", "DEMO-30202"),
    ("王小禾", "3班", "DEMO-30301"),
    ("陈小雨", "3班", "DEMO-30302"),
]
DEMO_PARENT_LINKS = [
    ("demo_parent_wang_father", "DEMO-30201", "父亲"),
    ("demo_parent_wang_mother", "DEMO-30201", "母亲"),
    ("demo_parent_wang_father", "DEMO-30301", "父亲"),
    ("demo_parent_li", "DEMO-30202", "家长"),
    ("demo_parent_chen", "DEMO-30302", "家长"),
]
DEMO_TEACHER_CLASSES = [
    ("demo_teacher_li", "2班", "语文", True),
    ("demo_teacher_wang", "2班", "数学", False),
    ("demo_teacher_wang", "3班", "数学", False),
    ("demo_teacher_chen", "3班", "语文", True),
    ("demo_teacher_zhao", "2班", "英语", False),
]


def _demo_password_hash(password: str | None = None) -> str:
    """使用提供的初始密码，或为普通种子脚本生成一次性随机口令。"""
    return hash_password(password or secrets.token_urlsafe(32))


def seed_users(
    database_engine: Engine = engine, initial_passwords: dict[str, str] | None = None
) -> None:
    """按稳定业务标识补齐演示数据；仅为新用户写入可选初始密码。"""
    initialize_database(database_engine)
    with Session(database_engine) as db:
        classes = {}
        for class_name in ("2班", "3班"):
            school_class = db.scalar(
                select(SchoolClass).where(
                    SchoolClass.school_year == SCHOOL_YEAR,
                    SchoolClass.grade == 3,
                    SchoolClass.name == class_name,
                )
            )
            if school_class is None:
                school_class = SchoolClass(
                    grade=3, name=class_name, school_year=SCHOOL_YEAR
                )
                db.add(school_class)
                db.flush()
            classes[class_name] = school_class

        users = {}
        for username, name, role in DEMO_USERS:
            user = db.scalar(select(User).where(User.username == username))
            if user is None:
                user = User(
                    username=username,
                    password_hash=_demo_password_hash(
                        initial_passwords.get(username) if initial_passwords else None
                    ),
                    name=name,
                    role=role,
                )
                db.add(user)
                db.flush()
            users[username] = user

        students = {}
        for name, class_name, student_no in DEMO_STUDENTS:
            student = db.scalar(select(Student).where(Student.student_no == student_no))
            if student is None:
                student = Student(
                    name=name, class_id=classes[class_name].id, student_no=student_no
                )
                db.add(student)
                db.flush()
            students[student_no] = student

        for username, student_no, relation in DEMO_PARENT_LINKS:
            parent_id = users[username].id
            student_id = students[student_no].id
            if db.get(ParentStudent, (parent_id, student_id)) is None:
                db.add(
                    ParentStudent(
                        parent_user_id=parent_id,
                        student_id=student_id,
                        relation=relation,
                    )
                )

        for username, class_name, subject, is_head_teacher in DEMO_TEACHER_CLASSES:
            teacher_id = users[username].id
            class_id = classes[class_name].id
            assignment = db.scalar(
                select(TeacherClass).where(
                    TeacherClass.teacher_user_id == teacher_id,
                    TeacherClass.class_id == class_id,
                    TeacherClass.subject == subject,
                )
            )
            if assignment is None:
                db.add(
                    TeacherClass(
                        teacher_user_id=teacher_id,
                        class_id=class_id,
                        subject=subject,
                        is_head_teacher=is_head_teacher,
                    )
                )
        db.commit()


if __name__ == "__main__":
    seed_users()
    print("演示用户、班级与关系数据已准备完成。")
