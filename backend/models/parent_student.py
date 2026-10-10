from sqlalchemy import ForeignKey, String, event, select
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.user import User


class ParentStudent(Base):
    """家长与学生的多对多关系，并记录亲属关系。"""

    __tablename__ = "parent_student"

    parent_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), primary_key=True
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id"), primary_key=True
    )
    relation: Mapped[str] = mapped_column(String(32), nullable=False)

    parent: Mapped[User] = relationship(back_populates="parent_links")
    student: Mapped["Student"] = relationship(back_populates="parent_links")


@event.listens_for(ParentStudent, "before_insert")
@event.listens_for(ParentStudent, "before_update")
def check_parent_role(mapper, connection, target):
    role = connection.scalar(select(User.role).where(User.id == target.parent_user_id))
    if role != "parent":
        raise ValueError("关联学生的用户必须是 parent")
