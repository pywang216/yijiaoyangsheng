"""旧接口与 V2 共用的消息处理和教师操作规则。"""

from sqlalchemy.orm import Session

from config import is_working_time
from models.ai_result import AIResult
from models.auto_reply import AutoReply
from models.message import Message
from models.reply import Reply
from services.ai_service import apply_message_rules, analyze_message, validate_analysis
from services.knowledge_service import find_knowledge


def save_message(
    db: Session,
    *,
    parent_id: str,
    student_name: str,
    message: str,
    sender_user_id: int | None = None,
    student_id: int | None = None,
    class_id: int | None = None,
    recipient_teacher_id: int | None = None,
) -> Message:
    """保存消息，并执行与旧接口完全相同的分析、分流和状态规则。"""
    record = Message(
        parent_id=parent_id,
        student_name=student_name,
        message=message,
        sender_user_id=sender_user_id,
        student_id=student_id,
        class_id=class_id,
        recipient_teacher_id=recipient_teacher_id,
    )
    db.add(record)
    db.flush()

    analysis = validate_analysis(analyze_message(message))
    analysis = validate_analysis(apply_message_rules(message, analysis))
    knowledge = find_knowledge(message, db) if analysis["type"] == "public_info" else None

    if knowledge:
        analysis["need_teacher"] = False
        analysis["summary"] = f"家长咨询公开信息，已匹配班级通知《{knowledge.title}》。"
        record.status = "processed"
        db.add(AutoReply(message_id=record.id, content=knowledge.content))
    elif analysis["type"] == "public_info":
        analysis["need_teacher"] = True
        feedback = "您的问题已记录，将由教师进一步确认。"
        if not is_working_time():
            feedback = "您的问题已记录，将在教师工作时间提醒处理。"
        db.add(AutoReply(message_id=record.id, content=feedback))
    elif analysis["need_teacher"] and not is_working_time():
        db.add(AutoReply(message_id=record.id, content="已记录，将在工作时间处理。"))

    db.add(AIResult(message_id=record.id, **analysis))
    db.commit()
    return record


def save_status(db: Session, record: Message, new_status: str) -> Message:
    record.status = new_status
    db.commit()
    db.refresh(record)
    return record


def save_reply(db: Session, record: Message, content: str) -> Reply:
    reply = Reply(message_id=record.id, content=content)
    db.add(reply)
    if record.status == "pending":
        record.status = "processed"
    db.commit()
    db.refresh(reply)
    return reply
