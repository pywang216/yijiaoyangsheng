from fastapi import FastAPI

from database import initialize_database
from models.ai_result import AIResult
from models.auto_reply import AutoReply
from models.knowledge_base import KnowledgeBase
from models.message import Message
from models.reply import Reply
from routers.message import router as message_router

app = FastAPI(
    title="以教养生——家校缓冲阀",
    description="家长消息提交接口的基础后端服务。",
)

initialize_database()
app.include_router(message_router)
