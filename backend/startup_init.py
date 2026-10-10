"""容器启动前的数据库初始化与可选演示数据准备。"""

import os

from sqlalchemy.engine import Engine

from config import demo_mode_enabled
from database import engine, initialize_database
from seed_knowledge import seed_knowledge
from seed_users import DEMO_USERS, seed_users

MIN_DEMO_PASSWORD_LENGTH = 12


def _demo_passwords(parent_password: str | None, teacher_password: str | None) -> dict[str, str]:
    """为首次创建的虚构账号提供初始密码，不记录密码内容。"""
    if not parent_password or not teacher_password:
        raise RuntimeError(
            "DEMO_MODE=true 时必须配置 DEMO_PARENT_PASSWORD 和 DEMO_TEACHER_PASSWORD"
        )
    if (
        len(parent_password) < MIN_DEMO_PASSWORD_LENGTH
        or len(teacher_password) < MIN_DEMO_PASSWORD_LENGTH
    ):
        raise RuntimeError("演示账号密码长度至少为 12 个字符")
    return {
        username: parent_password if role == "parent" else teacher_password
        for username, _name, role in DEMO_USERS
    }


def initialize_startup_data(
    database_engine: Engine = engine,
    *,
    demo_mode: bool,
    parent_password: str | None = None,
    teacher_password: str | None = None,
) -> None:
    """先建完整表；仅演示模式写入虚构数据，且不覆盖已有账号密码。"""
    initialize_database(database_engine)
    if not demo_mode:
        return

    seed_users(
        database_engine,
        initial_passwords=_demo_passwords(parent_password, teacher_password),
    )
    seed_knowledge(database_engine)


def main() -> None:
    initialize_startup_data(
        demo_mode=demo_mode_enabled(),
        parent_password=os.getenv("DEMO_PARENT_PASSWORD"),
        teacher_password=os.getenv("DEMO_TEACHER_PASSWORD"),
    )


if __name__ == "__main__":
    main()
