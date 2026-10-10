"""V2 定向留言接口的请求和返回结构。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from schemas.message import AIResultResponse, AutoReplyResponse, ReplyResponse


class DirectedMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: int
    recipient_teacher_id: int
    message: str = Field(min_length=1)


class DirectedMessageStatusUpdate(BaseModel):
    status: Literal["pending", "approved", "rejected", "waiting_parent"]


class DirectedMessageItem(BaseModel):
    id: int
    sender_user_id: int
    student_id: int
    student_name: str
    class_id: int
    class_name: str
    recipient_teacher_id: int
    recipient_teacher_name: str
    message: str
    status: str
    create_time: datetime
    priority: str | None
    summary: str | None
    emotion: str | None
    need_teacher: bool | None


class DirectedMessageDetail(BaseModel):
    message: DirectedMessageItem
    ai_result: AIResultResponse | None
    auto_reply: AutoReplyResponse | None
    replies: list[ReplyResponse]
