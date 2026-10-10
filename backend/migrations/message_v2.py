"""为旧 SQLite messages 表添加 V2 定向留言字段。"""

import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

NEW_COLUMNS = {
    "sender_user_id": "users",
    "student_id": "students",
    "class_id": "classes",
    "recipient_teacher_id": "users",
}


def migrate_message_v2(database_engine: Engine) -> Path | None:
    """仅迁移缺失字段；修改已有文件前使用 SQLite 在线备份。"""
    if database_engine.dialect.name != "sqlite":
        raise RuntimeError("当前 V2 迁移仅支持 SQLite")
    inspector = inspect(database_engine)
    if not inspector.has_table("messages"):
        return None
    existing = {column["name"] for column in inspector.get_columns("messages")}
    missing = [name for name in NEW_COLUMNS if name not in existing]
    if not missing:
        return None

    database_name = database_engine.url.database
    backup_path = None
    if database_name and database_name != ":memory:":
        source_path = Path(database_name).resolve()
        backup_fd, backup_name = tempfile.mkstemp(
            prefix=f"{source_path.stem}.pre-v2-", suffix=".db", dir=source_path.parent
        )
        os.close(backup_fd)
        backup_path = Path(backup_name)
        try:
            with closing(sqlite3.connect(source_path)) as source, closing(
                sqlite3.connect(backup_path)
            ) as backup:
                source.backup(backup)
                if backup.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("数据库备份校验失败，未执行迁移")
        except Exception:
            backup_path.unlink(missing_ok=True)
            raise

    with database_engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        current = {
            row[1] for row in connection.exec_driver_sql("PRAGMA table_info(messages)")
        }
        for name in (name for name in NEW_COLUMNS if name not in current):
            connection.execute(
                text(
                    f"ALTER TABLE messages ADD COLUMN {name} "
                    f"INTEGER REFERENCES {NEW_COLUMNS[name]}(id)"
                )
            )
    return backup_path
