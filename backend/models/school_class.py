from datetime import datetime

from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class SchoolClass(Base):
    """学校班级；Python 类名避免与关键字 class 冲突。"""

    __tablename__ = "classes"
    __table_args__ = (
        UniqueConstraint("school_year", "grade", "name", name="uq_class_year_grade_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    grade: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    school_year: Mapped[str] = mapped_column(String(16), nullable=False)
    create_time: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, nullable=False
    )

    students: Mapped[list["Student"]] = relationship(back_populates="school_class")
    teaching_assignments: Mapped[list["TeacherClass"]] = relationship(
        back_populates="school_class"
    )
