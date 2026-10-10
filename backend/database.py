import os
import sqlite3

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import ArgumentError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from dotenv import load_dotenv

from migrations.message_v2 import migrate_message_v2

load_dotenv()

DEFAULT_DATABASE_URL = "sqlite:///./messages.db"


def create_database_engine(database_url: str | None = None) -> Engine:
    """未配置时使用本地 SQLite；已配置时绝不静默回退。"""
    value = database_url if database_url is not None else os.getenv("DATABASE_URL")
    if value is None:
        value = DEFAULT_DATABASE_URL
    if not value.strip():
        raise RuntimeError("DATABASE_URL 已设置但为空")
    try:
        url = make_url(value)
    except (ArgumentError, ValueError, TypeError):
        raise RuntimeError("DATABASE_URL 格式无效") from None

    if url.drivername == "sqlite":
        options = {"connect_args": {"check_same_thread": False}}
    elif url.drivername == "mysql+pymysql":
        url = url.update_query_dict({"charset": "utf8mb4"})
        options = {"pool_pre_ping": True}
    else:
        raise RuntimeError("DATABASE_URL 仅支持 sqlite 或 mysql+pymysql")
    try:
        return create_engine(url, **options)
    except (ImportError, SQLAlchemyError, ValueError):
        raise RuntimeError("数据库驱动或 DATABASE_URL 配置无效") from None


engine = create_database_engine()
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


def _register_models() -> None:
    """让脚本入口也能初始化完整 V2 表，而不依赖 main.py 的导入顺序。"""
    from models import (  # noqa: F401
        ai_result, auto_reply, knowledge_base, message, parent_student,
        reply, school_class, student, teacher_class, user,
    )


def _prepare_mysql_schema(database_engine: Engine) -> None:
    for table in Base.metadata.tables.values():
        table.dialect_options["mysql"]["engine"] = "InnoDB"
        table.dialect_options["mysql"]["charset"] = "utf8mb4"

    inspector = inspect(database_engine)
    for table in Base.metadata.tables.values():
        if inspector.has_table(table.name):
            existing = {column["name"] for column in inspector.get_columns(table.name)}
            missing = set(table.columns.keys()) - existing
            if missing:
                names = ", ".join(sorted(missing))
                raise RuntimeError(
                    f"现有 MySQL 表 {table.name} 缺少字段 {names}；请先执行版本迁移"
                )


def initialize_database(database_engine: Engine = engine):
    """新库建完整表；旧 SQLite 保留原迁移，旧 MySQL 缺列需单独迁移。"""
    _register_models()
    try:
        if database_engine.dialect.name == "mysql":
            _prepare_mysql_schema(database_engine)
        Base.metadata.create_all(bind=database_engine)
        if database_engine.dialect.name != "sqlite":
            return None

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
    except OperationalError:
        raise RuntimeError("数据库连接失败；请检查地址、账号、密码和网络，未回退到 SQLite") from None
    except SQLAlchemyError:
        raise RuntimeError("数据库初始化失败；请检查表结构和数据库权限，未回退到 SQLite") from None


def get_db():
    """为每个请求提供数据库会话，并在请求结束后关闭它。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
