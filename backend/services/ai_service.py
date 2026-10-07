import json
import os

from openai import OpenAI

ALLOWED_TYPES = {"leave_request", "public_info", "teacher_feedback", "general"}
ALLOWED_PRIORITIES = {"low", "medium", "high"}
ALLOWED_EMOTIONS = {"normal", "angry"}


def _fallback_analysis() -> dict[str, str | bool]:
    """在 API 不可用或输出异常时采取的安全结果。"""
    return {
        "type": "general",
        "priority": "medium",
        "need_teacher": True,
        "emotion": "normal",
        "summary": "事实：系统无法确认消息分类；家长诉求：请教师核实并处理。",
    }


def analyze_message(message: str) -> dict[str, object]:
    """调用 DeepSeek 生成固定结构的消息分析；未配置密钥时安全降级。"""
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        return _fallback_analysis()

    try:
        client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
        for _ in range(2):
            response = client.chat.completions.create(
                model=os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "请分析家长消息，只输出一个 JSON 对象，且必须包含 type、priority、"
                            "need_teacher、emotion、summary 五个字段；need_teacher 必须是布尔值。"
                            "type 仅能是 leave_request、public_info、teacher_feedback、general；"
                            "priority 仅能是 low、medium、high；emotion 仅能是 normal、angry。"
                            "分类规则：包含“怎么办”“怎么回事”“投诉”时为 teacher_feedback、"
                            "high、angry；包含“请假”时为 leave_request、medium、normal；"
                            "包含“几点”“什么时候”时为 public_info、low、normal。"
                            "当 emotion 为 angry 时，summary 必须使用“事实：…；家长诉求：…”格式，"
                            "提取可核实事实和诉求，不要把原始消息直接当作事实。"
                        ),
                    },
                    {"role": "user", "content": message},
                ],
                response_format={"type": "json_object"},
                extra_body={"thinking": {"type": "disabled"}},
                temperature=0.2,
                max_tokens=512,
            )
            content = response.choices[0].message.content
            if not isinstance(content, str) or not content.strip():
                continue
            try:
                analysis = json.loads(content)
            except json.JSONDecodeError:
                continue
            return analysis if isinstance(analysis, dict) else _fallback_analysis()
    except Exception:
        return _fallback_analysis()
    return _fallback_analysis()


def validate_analysis(analysis: dict[str, object]) -> dict[str, str | bool]:
    """校验 AI 建议，并应用不允许由 AI 覆盖的业务规则。"""
    required_fields = {"type", "priority", "need_teacher", "emotion", "summary"}
    if set(analysis) != required_fields:
        return _fallback_analysis()

    message_type = analysis["type"]
    priority = analysis["priority"]
    need_teacher = analysis["need_teacher"]
    raw_emotion = analysis["emotion"]
    summary = analysis["summary"]
    if (
        message_type not in ALLOWED_TYPES
        or priority not in ALLOWED_PRIORITIES
        or not isinstance(need_teacher, bool)
        or not isinstance(summary, str)
        or not summary.strip()
    ):
        return _fallback_analysis()

    emotion = (
        raw_emotion
        if isinstance(raw_emotion, str) and raw_emotion in ALLOWED_EMOTIONS
        else "normal"
    )

    result = {
        "type": message_type,
        "priority": priority,
        "need_teacher": need_teacher,
        "emotion": emotion,
        "summary": summary,
    }
    if message_type in {"teacher_feedback", "leave_request", "general"}:
        result["need_teacher"] = True
    if emotion == "angry" and not (
        summary.startswith("事实：") and "家长诉求：" in summary
    ):
        result["summary"] = "事实：需教师核实消息反映的情况；家长诉求：请教师关注并反馈。"
    return result


def apply_message_rules(
    message: str, analysis: dict[str, str | bool]
) -> dict[str, str | bool]:
    """执行已确认的 MVP 关键词分类规则，避免模型分类漂移。"""
    result = dict(analysis)
    if any(keyword in message for keyword in ("怎么办", "怎么回事", "投诉")):
        result.update(
            {
                "type": "teacher_feedback",
                "priority": "high",
                "need_teacher": True,
                "emotion": "angry",
            }
        )
    elif "请假" in message:
        result.update(
            {
                "type": "leave_request",
                "priority": "medium",
                "need_teacher": True,
                "emotion": "normal",
            }
        )
    elif any(keyword in message for keyword in ("几点", "什么时候")):
        result.update(
            {
                "type": "public_info",
                "priority": "low",
                "need_teacher": False,
                "emotion": "normal",
            }
        )
    return result
