from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from config import is_working_time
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
from services.ai_service import apply_message_rules, analyze_message, validate_analysis
from services.knowledge_service import find_knowledge

router = APIRouter(prefix="/message", tags=["消息"])


@router.post("/send", response_model=MessageSendResponse)
def send_message(
    parent_message: ParentMessage, db: Session = Depends(get_db)
) -> dict[str, str | int]:
    """校验并保存家长消息及其模拟 AI 分析结果。"""
    message_record = Message(**parent_message.model_dump())
    db.add(message_record)
    db.flush()

    analysis = validate_analysis(analyze_message(parent_message.message))
    analysis = validate_analysis(apply_message_rules(parent_message.message, analysis))
    knowledge = (
        find_knowledge(parent_message.message, db)
        if analysis["type"] == "public_info"
        else None
    )

    if knowledge:
        analysis["need_teacher"] = False
        db.add(AutoReply(message_id=message_record.id, content=knowledge.content))
    elif analysis["type"] == "public_info":
        analysis["need_teacher"] = True
        feedback = "您的问题已记录，将由教师进一步确认。"
        if not is_working_time():
            feedback = "您的问题已记录，将在教师工作时间提醒处理。"
        db.add(AutoReply(message_id=message_record.id, content=feedback))
    elif analysis["need_teacher"] and not is_working_time():
        db.add(
            AutoReply(
                message_id=message_record.id,
                content="已记录，将在工作时间处理。",
            )
        )

    db.add(AIResult(message_id=message_record.id, **analysis))

    db.commit()

    return {
        "message_id": message_record.id,
        "status": "success",
        "message": "消息已收到",
    }


@router.get("/list", response_model=list[MessageListItem])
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


@router.get("/{message_id}/detail", response_model=MessageDetailResponse)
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


@router.put("/{message_id}/status", response_model=MessageResponse)
def update_message_status(
    message_id: int,
    status_update: MessageStatusUpdate,
    db: Session = Depends(get_db),
) -> Message:
    """按消息 ID 更新处理状态，并返回更新后的记录。"""
    message_record = db.query(Message).filter(Message.id == message_id).first()
    if message_record is None:
        raise HTTPException(status_code=404, detail="消息不存在")

    message_record.status = status_update.status
    db.commit()
    db.refresh(message_record)
    return message_record


@router.post("/{message_id}/reply", response_model=ReplyResponse)
def create_reply(
    message_id: int, reply: ReplyCreate, db: Session = Depends(get_db)
) -> Reply:
    """保存教师回复；待处理消息在回复后自动标记为已处理。"""
    message_record = db.query(Message).filter(Message.id == message_id).first()
    if message_record is None:
        raise HTTPException(status_code=404, detail="消息不存在")

    reply_record = Reply(message_id=message_record.id, content=reply.content)
    db.add(reply_record)
    if message_record.status == "pending":
        message_record.status = "processed"
    db.commit()
    db.refresh(reply_record)
    return reply_record
