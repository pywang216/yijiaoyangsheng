"""基于家长、学生和指定任课教师关系的 V2 留言接口。"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models.ai_result import AIResult
from models.auto_reply import AutoReply
from models.message import Message
from models.parent_student import ParentStudent
from models.reply import Reply
from models.school_class import SchoolClass
from models.student import Student
from models.teacher_class import TeacherClass
from models.user import User
from routers.auth import get_current_user
from routers.relations import require_parent, require_teacher
from schemas.message import ReplyCreate, ReplyResponse
from schemas.message_v2 import (
    DirectedMessageCreate,
    DirectedMessageDetail,
    DirectedMessageItem,
    DirectedMessageStatusUpdate,
)
from services.message_service import save_message, save_reply, save_status

router = APIRouter(prefix="/v2", tags=["V2 定向留言"])


def _authorized_message(db: Session, message_id: int, user: User) -> Message:
    if user.role == "parent":
        owner_filter = Message.sender_user_id == user.id
    elif user.role == "teacher":
        owner_filter = Message.recipient_teacher_id == user.id
    else:
        raise HTTPException(status_code=403, detail="无权访问")
    record = db.scalar(
        select(Message).where(
            Message.id == message_id, Message.sender_user_id.is_not(None), owner_filter
        )
    )
    if record is None:
        raise HTTPException(status_code=404, detail="消息不存在")
    return record


def _message_items(db: Session, records: list[Message]) -> list[DirectedMessageItem]:
    if not records:
        return []
    class_ids = {record.class_id for record in records}
    teacher_ids = {record.recipient_teacher_id for record in records}
    message_ids = {record.id for record in records}
    classes = {
        item.id: item
        for item in db.scalars(select(SchoolClass).where(SchoolClass.id.in_(class_ids)))
    }
    teachers = {
        item.id: item for item in db.scalars(select(User).where(User.id.in_(teacher_ids)))
    }
    analyses = {
        item.message_id: item
        for item in db.scalars(
            select(AIResult)
            .where(AIResult.message_id.in_(message_ids))
            .order_by(AIResult.id)
        )
    }
    return [
        DirectedMessageItem(
            id=record.id,
            sender_user_id=record.sender_user_id,
            student_id=record.student_id,
            student_name=record.student_name,
            class_id=record.class_id,
            class_name=classes[record.class_id].name,
            recipient_teacher_id=record.recipient_teacher_id,
            recipient_teacher_name=teachers[record.recipient_teacher_id].name,
            message=record.message,
            status=record.status,
            create_time=record.create_time,
            priority=analyses[record.id].priority if record.id in analyses else None,
            summary=analyses[record.id].summary if record.id in analyses else None,
            emotion=analyses[record.id].emotion if record.id in analyses else None,
            need_teacher=analyses[record.id].need_teacher if record.id in analyses else None,
        )
        for record in records
    ]


@router.post("/messages", response_model=DirectedMessageItem)
def create_directed_message(
    data: DirectedMessageCreate,
    parent: User = Depends(require_parent),
    db: Session = Depends(get_db),
):
    """核验家长绑定和任教关系，并沿用现有 AI 消息处理流程。"""
    student = db.scalar(
        select(Student)
        .join(ParentStudent, ParentStudent.student_id == Student.id)
        .where(Student.id == data.student_id, ParentStudent.parent_user_id == parent.id)
    )
    if student is None:
        raise HTTPException(status_code=403, detail="无权为该学生留言")
    assignment_id = db.scalar(
        select(TeacherClass.id)
        .join(User, TeacherClass.teacher_user_id == User.id)
        .where(
            TeacherClass.teacher_user_id == data.recipient_teacher_id,
            TeacherClass.class_id == student.class_id,
            User.role == "teacher",
            User.is_active.is_(True),
        )
    )
    if assignment_id is None:
        raise HTTPException(status_code=403, detail="指定教师未任教该学生所在班级")

    record = save_message(
        db,
        parent_id=str(parent.id),
        student_name=student.name,
        message=data.message,
        sender_user_id=parent.id,
        student_id=student.id,
        class_id=student.class_id,
        recipient_teacher_id=data.recipient_teacher_id,
    )
    return _message_items(db, [record])[0]


@router.get("/parent/messages", response_model=list[DirectedMessageItem])
def list_parent_messages(
    parent: User = Depends(require_parent), db: Session = Depends(get_db)
):
    """只列出当前家长发送的 V2 留言。"""
    records = db.scalars(
        select(Message)
        .where(Message.sender_user_id == parent.id)
        .order_by(Message.create_time.desc(), Message.id.desc())
    ).all()
    return _message_items(db, records)


@router.get("/teacher/messages", response_model=list[DirectedMessageItem])
def list_teacher_messages(
    class_id: int | None = Query(default=None, gt=0),
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """按接收教师过滤；班级筛选只会缩小其已有留言范围。"""
    query = select(Message).where(
        Message.recipient_teacher_id == teacher.id, Message.sender_user_id.is_not(None)
    )
    if class_id is not None:
        query = query.where(Message.class_id == class_id)
    records = db.scalars(query.order_by(Message.create_time.desc(), Message.id.desc())).all()
    return _message_items(db, records)


@router.get("/messages/{message_id}", response_model=DirectedMessageDetail)
def get_directed_message(
    message_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """家长看自己发送的消息，教师看指定给自己的消息。"""
    record = _authorized_message(db, message_id, user)
    return DirectedMessageDetail(
        message=_message_items(db, [record])[0],
        ai_result=db.scalar(select(AIResult).where(AIResult.message_id == record.id)),
        auto_reply=db.scalar(select(AutoReply).where(AutoReply.message_id == record.id)),
        replies=db.scalars(
            select(Reply)
            .where(Reply.message_id == record.id)
            .order_by(Reply.create_time, Reply.id)
        ).all(),
    )


@router.put("/messages/{message_id}/status", response_model=DirectedMessageItem)
def update_directed_status(
    message_id: int,
    data: DirectedMessageStatusUpdate,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """仅接收教师可修改状态；已处理状态只能由系统自动设置。"""
    record = _authorized_message(db, message_id, teacher)
    save_status(db, record, data.status)
    return _message_items(db, [record])[0]


@router.post("/messages/{message_id}/reply", response_model=ReplyResponse)
def create_directed_reply(
    message_id: int,
    data: ReplyCreate,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """仅接收教师可回复，沿用 pending 自动转 processed 的规则。"""
    record = _authorized_message(db, message_id, teacher)
    return save_reply(db, record, data.content)
