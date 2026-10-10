"""班级关系查询接口的返回结构。"""

from pydantic import BaseModel


class ClassInfo(BaseModel):
    id: int
    grade: int
    name: str
    school_year: str


class ParentStudentInfo(BaseModel):
    student_id: int
    name: str
    student_no: str | None
    relation: str
    class_info: ClassInfo


class StudentTeacherInfo(BaseModel):
    teacher_id: int
    name: str
    subject: str
    is_head_teacher: bool


class TeacherClassInfo(BaseModel):
    class_info: ClassInfo
    subject: str
    is_head_teacher: bool
