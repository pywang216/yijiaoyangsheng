import os
from datetime import datetime, time
from zoneinfo import ZoneInfo
from dotenv import load_dotenv


load_dotenv()


def legacy_message_api_enabled() -> bool:
    """只有显式设为 true 才暴露未鉴权的旧消息接口。"""
    return os.getenv("ENABLE_LEGACY_MESSAGE_API", "").strip().lower() == "true"


def demo_mode_enabled() -> bool:
    """只有显式设为 true 才在容器启动时写入虚构演示数据。"""
    return os.getenv("DEMO_MODE", "").strip().lower() == "true"


WORK_TIMEZONE = os.getenv("WORK_TIMEZONE", "Asia/Shanghai")
WORK_START_TIME = os.getenv("WORK_START_TIME", "09:00")
WORK_END_TIME = os.getenv("WORK_END_TIME", "18:00")
WORKDAYS = {
    int(day)
    for day in os.getenv("WORKDAYS", "1,2,3,4,5").split(",")
    if day.strip()
}


def is_working_time(now: datetime | None = None) -> bool:
    """判断给定时间是否处于教师工作时间。"""
    current_time = now.astimezone(ZoneInfo(WORK_TIMEZONE)) if now else datetime.now(
        ZoneInfo(WORK_TIMEZONE)
    )
    start_time = time.fromisoformat(WORK_START_TIME)
    end_time = time.fromisoformat(WORK_END_TIME)
    return current_time.isoweekday() in WORKDAYS and start_time <= current_time.time() < end_time
