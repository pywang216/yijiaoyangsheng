from sqlalchemy.orm import Session

from models.knowledge_base import KnowledgeBase


def find_knowledge(message: str, db: Session) -> KnowledgeBase | None:
    """仅在问题包含知识条目完整标题时返回结果，避免弱匹配误答。"""
    for item in db.query(KnowledgeBase).all():
        if item.title in message:
            return item
    return None
