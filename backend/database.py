from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = "sqlite:///./messages.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """所有数据库模型共享的基类。"""


def initialize_database():
    """创建数据表，并为旧版 AI 结果表补充新增字段。"""
    Base.metadata.create_all(bind=engine)

    columns = {column["name"] for column in inspect(engine).get_columns("ai_results")}
    with engine.begin() as connection:
        if "emotion" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE ai_results "
                    "ADD COLUMN emotion VARCHAR NOT NULL DEFAULT 'normal'"
                )
            )
        if "summary" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE ai_results "
                    "ADD COLUMN summary VARCHAR NOT NULL DEFAULT ''"
                )
            )


def get_db():
    """为每个请求提供数据库会话，并在请求结束后关闭它。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
