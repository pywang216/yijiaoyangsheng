from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from config import legacy_message_api_enabled
from database import get_db
from models.ai_result import AIResult
from models.auto_reply import AutoReply
from models.message import Message
from models.reply import Reply
from schemas.message import (
    MessageDetailResponse,
    MessageListItem,
    MessageResponse,
    MessageSendResponse,
    MessageStatusUpdate,
    ParentMessage,
    ReplyCreate,
    ReplyResponse,
)
from services.message_service import save_message, save_reply, save_status

legacy_router = APIRouter(prefix="/message", tags=["消息"])


@legacy_router.post("/send", response_model=MessageSendResponse)
def send_message(
    parent_message: ParentMessage, db: Session = Depends(get_db)
) -> dict[str, str | int]:
    """校验并保存家长消息及其模拟 AI 分析结果。"""
    message_record = save_message(db, **parent_message.model_dump())

    return {
        "message_id": message_record.id,
        "status": "success",
        "message": "消息已收到",
    }


@legacy_router.get("/list", response_model=list[MessageListItem])
def list_messages(db: Session = Depends(get_db)) -> list[MessageListItem]:
    """查询并返回数据库中的全部消息记录。"""
    messages = db.query(Message).all()
    ai_results = {}
    if messages:
        message_ids = [message.id for message in messages]
        ai_results = {
            result.message_id: result
            for result in db.query(AIResult)
            .filter(AIResult.message_id.in_(message_ids))
            .all()
        }

    response_items = []
    for message in messages:
        ai_result = ai_results.get(message.id)
        response_items.append(
            MessageListItem(
                id=message.id,
                parent_id=message.parent_id,
                student_name=message.student_name,
                message=message.message,
                status=message.status,
                create_time=message.create_time,
                priority=ai_result.priority if ai_result else None,
                summary=ai_result.summary if ai_result else None,
                emotion=ai_result.emotion if ai_result else None,
                need_teacher=ai_result.need_teacher if ai_result else None,
            )
        )
    return response_items


@legacy_router.get("/{message_id}/detail", response_model=MessageDetailResponse)
def get_message_detail(
    message_id: int, db: Session = Depends(get_db)
) -> MessageDetailResponse:
    """返回指定消息、分析结果、自动回复和教师回复。"""
    message_record = db.query(Message).filter(Message.id == message_id).first()
    if message_record is None:
        raise HTTPException(status_code=404, detail="消息不存在")

    return MessageDetailResponse(
        message=message_record,
        ai_result=db.query(AIResult).filter(AIResult.message_id == message_id).first(),
        auto_reply=(
            db.query(AutoReply).filter(AutoReply.message_id == message_id).first()
        ),
        replies=(
            db.query(Reply)
            .filter(Reply.message_id == message_id)
            .order_by(Reply.create_time)
            .all()
        ),
    )


@legacy_router.put("/{message_id}/status", response_model=MessageResponse)
def update_message_status(
    message_id: int,
    status_update: MessageStatusUpdate,
    db: Session = Depends(get_db),
) -> Message:
    """按消息 ID 更新处理状态，并返回更新后的记录。"""
    message_record = db.query(Message).filter(Message.id == message_id).first()
    if message_record is None:
        raise HTTPException(status_code=404, detail="消息不存在")

    return save_status(db, message_record, status_update.status)


@legacy_router.post("/{message_id}/reply", response_model=ReplyResponse)
def create_reply(
    message_id: int, reply: ReplyCreate, db: Session = Depends(get_db)
) -> Reply:
    """保存教师回复；待处理消息在回复后自动标记为已处理。"""
    message_record = db.query(Message).filter(Message.id == message_id).first()
    if message_record is None:
        raise HTTPException(status_code=404, detail="消息不存在")

    return save_reply(db, message_record, reply.content)


def get_legacy_message_router() -> APIRouter:
    return legacy_router if legacy_message_api_enabled() else APIRouter()


router = get_legacy_message_router()
