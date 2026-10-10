"""交互式设置演示用户密码；不会在命令行参数中传递明文密码。"""

import argparse
import getpass
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from database import engine
from models.user import User
from seed_users import DEMO_USERS
from services.password_service import hash_password

DEMO_USERNAMES = {username for username, _, _ in DEMO_USERS}


def set_demo_password(username: str, password: str, database_engine: Engine = engine) -> None:
    if username not in DEMO_USERNAMES:
        raise ValueError("只允许设置演示账号密码")
    if len(password) < 12:
        raise ValueError("密码至少需要 12 个字符")
    with Session(database_engine) as db:
        user = db.scalar(select(User).where(User.username == username))
        if user is None:
            raise ValueError("演示账号不存在，请先运行 seed_users.py")
        user.password_hash = hash_password(password)
        db.commit()


if __name__ == "__main__":
    if Path.cwd().resolve() != Path(__file__).resolve().parent:
        raise SystemExit("请先进入 backend 目录，再运行本脚本")
    parser = argparse.ArgumentParser(description="交互式设置演示账号密码")
    parser.add_argument("username", help="演示账号用户名，例如 demo_parent_wang_father")
    args = parser.parse_args()
    if args.username not in DEMO_USERNAMES:
        parser.error("只允许设置演示账号密码")
    password = getpass.getpass("请输入新密码（至少 12 个字符）：")
    confirm = getpass.getpass("请再次输入新密码：")
    if len(password) < 12 or password != confirm:
        raise SystemExit("密码长度不足或两次输入不一致，未修改数据库")
    try:
        set_demo_password(args.username, password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print(f"已更新演示账号 {args.username} 的密码。")
