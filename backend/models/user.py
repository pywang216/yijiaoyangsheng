from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class User(Base):
    """家长与教师共用的用户表。"""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('parent', 'teacher')", name="valid_user_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    create_time: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, nullable=False
    )

    parent_links: Mapped[list["ParentStudent"]] = relationship(back_populates="parent")
    teaching_assignments: Mapped[list["TeacherClass"]] = relationship(
        back_populates="teacher"
    )
