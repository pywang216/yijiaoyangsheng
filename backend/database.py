import sqlite3

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from migrations.message_v2 import migrate_message_v2

DATABASE_URL = "sqlite:///./messages.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@event.listens_for(Engine, "connect")
def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    """为每个 SQLite 连接开启外键约束。"""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class Base(DeclarativeBase):
    """所有数据库模型共享的基类。"""


def initialize_database(database_engine: Engine = engine):
    """创建数据表，并为旧版 AI 结果表补充新增字段。"""
    Base.metadata.create_all(bind=database_engine)
    backup_path = migrate_message_v2(database_engine)

    columns = {column["name"] for column in inspect(database_engine).get_columns("ai_results")}
    with database_engine.begin() as connection:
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
    return backup_path


def get_db():
    """为每个请求提供数据库会话，并在请求结束后关闭它。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
