from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint, event, select
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.user import User


class TeacherClass(Base):
    """教师任教班级与科目。"""

    __tablename__ = "teacher_class"
    __table_args__ = (
        UniqueConstraint(
            "teacher_user_id", "class_id", "subject", name="uq_teacher_class_subject"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), nullable=False)
    subject: Mapped[str] = mapped_column(String(64), nullable=False)
    is_head_teacher: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    teacher: Mapped[User] = relationship(back_populates="teaching_assignments")
    school_class: Mapped["SchoolClass"] = relationship(
        back_populates="teaching_assignments"
    )


@event.listens_for(TeacherClass, "before_insert")
@event.listens_for(TeacherClass, "before_update")
def check_teacher_role(mapper, connection, target):
    role = connection.scalar(select(User.role).where(User.id == target.teacher_user_id))
    if role != "teacher":
        raise ValueError("任教班级的用户必须是 teacher")
