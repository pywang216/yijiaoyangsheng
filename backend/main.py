from fastapi import FastAPI

from database import initialize_database
from models.ai_result import AIResult
from models.auto_reply import AutoReply
from models.knowledge_base import KnowledgeBase
from models.message import Message
from models.parent_student import ParentStudent
from models.reply import Reply
from models.school_class import SchoolClass
from models.student import Student
from models.teacher_class import TeacherClass
from models.user import User
from routers.auth import router as auth_router
from routers.message import router as message_router
from routers.message_v2 import router as message_v2_router
from routers.relations import parent_router, teacher_router

app = FastAPI(
    title="以教养生——家校缓冲阀",
    description="家长消息提交接口的基础后端服务。",
)

initialize_database()
app.include_router(auth_router)
# 上线阻塞：旧 /message 接口未鉴权，正式发布 V2 前必须关闭或加正确鉴权。
app.include_router(message_router)
app.include_router(message_v2_router)
app.include_router(parent_router)
app.include_router(teacher_router)
