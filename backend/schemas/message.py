from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ParentMessage(BaseModel):
    """家长发送给学校的消息数据。"""

    parent_id: str = Field(min_length=1, description="家长编号")
    student_name: str = Field(min_length=1, description="学生姓名")
    message: str = Field(min_length=1, description="家长消息内容")


class MessageResponse(BaseModel):
    """返回给客户端的消息记录。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_id: str
    student_name: str
    message: str
    status: str
    create_time: datetime


class MessageSendResponse(BaseModel):
    """消息提交成功后的确认数据。"""

    message_id: int
    status: str
    message: str


class AIResultResponse(BaseModel):
    """返回给客户端的 AI 分析结果。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: int
    type: str
    priority: str
    need_teacher: bool
    emotion: str
    summary: str
    create_time: datetime


class AutoReplyResponse(BaseModel):
    """返回给客户端的系统自动回复。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: int
    content: str
    create_time: datetime


class MessageListItem(MessageResponse):
    """教师任务列表中的消息及其可用 AI 分析字段。"""

    priority: str | None = None
    summary: str | None = None
    emotion: str | None = None
    need_teacher: bool | None = None


class MessageDetailResponse(BaseModel):
    """消息详情及其关联的分析和回复。"""

    message: MessageResponse
    ai_result: AIResultResponse | None = None
    auto_reply: AutoReplyResponse | None = None
    replies: list["ReplyResponse"] = Field(default_factory=list)


class MessageStatusUpdate(BaseModel):
    """更新消息处理状态的请求数据。"""

    status: Literal[
        "pending", "approved", "rejected", "waiting_parent", "processed"
    ]


class ReplyCreate(BaseModel):
    """教师提交回复的请求数据。"""

    content: str = Field(min_length=1, description="教师回复内容")


class ReplyResponse(BaseModel):
    """返回给客户端的教师回复记录。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: int
    content: str
    create_time: datetime
