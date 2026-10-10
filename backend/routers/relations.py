"""家长、学生与教师的只读关系查询。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models.parent_student import ParentStudent
from models.school_class import SchoolClass
from models.student import Student
from models.teacher_class import TeacherClass
from models.user import User
from routers.auth import get_current_user
from schemas.relations import (
    ClassInfo,
    ParentStudentInfo,
    StudentTeacherInfo,
    TeacherClassInfo,
)

parent_router = APIRouter(prefix="/parent", tags=["家长班级关系"])
teacher_router = APIRouter(prefix="/teacher", tags=["教师班级关系"])


def require_parent(user: User = Depends(get_current_user)) -> User:
    if user.role != "parent":
        raise HTTPException(status_code=403, detail="仅家长可访问")
    return user


def require_teacher(user: User = Depends(get_current_user)) -> User:
    if user.role != "teacher":
        raise HTTPException(status_code=403, detail="仅教师可访问")
    return user


def _class_info(school_class: SchoolClass) -> ClassInfo:
    return ClassInfo(
        id=school_class.id,
        grade=school_class.grade,
        name=school_class.name,
        school_year=school_class.school_year,
    )


@parent_router.get("/students", response_model=list[ParentStudentInfo])
def list_parent_students(
    parent: User = Depends(require_parent), db: Session = Depends(get_db)
):
    """只返回当前登录家长绑定的学生。"""
    rows = db.execute(
        select(ParentStudent, Student, SchoolClass)
        .join(Student, ParentStudent.student_id == Student.id)
        .join(SchoolClass, Student.class_id == SchoolClass.id)
        .where(ParentStudent.parent_user_id == parent.id)
        .order_by(Student.id)
    ).all()
    return [
        ParentStudentInfo(
            student_id=student.id,
            name=student.name,
            student_no=student.student_no,
            relation=link.relation,
            class_info=_class_info(school_class),
        )
        for link, student, school_class in rows
    ]


@parent_router.get(
    "/students/{student_id}/teachers", response_model=list[StudentTeacherInfo]
)
def list_student_teachers(
    student_id: int,
    parent: User = Depends(require_parent),
    db: Session = Depends(get_db),
):
    """校验家长与学生的绑定后，仅查询该学生所在班级的任教记录。"""
    class_id = db.scalar(
        select(Student.class_id)
        .join(ParentStudent, ParentStudent.student_id == Student.id)
        .where(Student.id == student_id, ParentStudent.parent_user_id == parent.id)
    )
    if class_id is None:
        raise HTTPException(status_code=403, detail="无权查询该学生")

    rows = db.execute(
        select(TeacherClass, User)
        .join(User, TeacherClass.teacher_user_id == User.id)
        .where(TeacherClass.class_id == class_id)
        .order_by(TeacherClass.id)
    ).all()
    return [
        StudentTeacherInfo(
            teacher_id=teacher.id,
            name=teacher.name,
            subject=assignment.subject,
            is_head_teacher=assignment.is_head_teacher,
        )
        for assignment, teacher in rows
    ]


@teacher_router.get("/classes", response_model=list[TeacherClassInfo])
def list_teacher_classes(
    teacher: User = Depends(require_teacher), db: Session = Depends(get_db)
):
    """返回当前登录教师在各班的任教信息。"""
    rows = db.execute(
        select(TeacherClass, SchoolClass)
        .join(SchoolClass, TeacherClass.class_id == SchoolClass.id)
        .where(TeacherClass.teacher_user_id == teacher.id)
        .order_by(SchoolClass.id, TeacherClass.id)
    ).all()
    return [
        TeacherClassInfo(
            class_info=_class_info(school_class),
            subject=assignment.subject,
            is_head_teacher=assignment.is_head_teacher,
        )
        for assignment, school_class in rows
    ]
