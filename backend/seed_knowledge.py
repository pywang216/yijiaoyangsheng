from datetime import date

from sqlalchemy import select

from database import SessionLocal, engine
from models.knowledge_base import KnowledgeBase

DEMO_NOTICES = [
    {
        "title": "9月30日几点到校",
        "content": "学生请于7:30前到校。",
        "date": date(2026, 9, 30),
    },
    {
        "title": "国庆放假通知",
        "content": "按学校国庆假期安排执行。",
        "date": date(2026, 10, 1),
    },
    {
        "title": "家长会通知",
        "content": "家长会时间为周五18:30。",
        "date": date(2026, 10, 9),
    },
    {
        "title": "秋季运动会通知",
        "content": "请学生穿着舒适运动服并按时参加。",
        "date": date(2026, 10, 16),
    },
]


def seed_knowledge() -> None:
    """写入演示通知；同标题记录已存在时跳过。"""
    KnowledgeBase.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing_titles = set(db.scalars(select(KnowledgeBase.title)).all())
        notices_to_add = [
            KnowledgeBase(**notice)
            for notice in DEMO_NOTICES
            if notice["title"] not in existing_titles
        ]
        db.add_all(notices_to_add)
        db.commit()
        print(f"新增 {len(notices_to_add)} 条演示通知。")
    finally:
        db.close()


if __name__ == "__main__":
    seed_knowledge()
