import math
import re
from uuid import UUID

EMOTIONS = {"happy", "neutral", "sad", "angry", "fear", "surprise", "disgust"}
GOALS = {"adaptive", "relax", "focus", "social"}
PERIODS = {"morning", "afternoon", "evening", "night"}
LIGHT_BOUNDS = {"brightness": (10, 100), "temperature": (2200, 6500)}


class ValidationError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def require(condition, message, status=400):
    if not condition:
        raise ValidationError(message, status)


def object_value(value, name):
    require(isinstance(value, dict), name + " 必须是 JSON 对象")
    return value


def number(value, minimum, maximum, name):
    require(type(value) in (int, float) and math.isfinite(value), name + " 必须是有限数值")
    require(minimum <= value <= maximum, name + " 超出范围")
    return value


def text(value, name, maximum=2000):
    require(isinstance(value, str) and len(value) <= maximum, name + " 必须是长度合适的文本")
    return value


def user_id(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value), "user_id 仅支持字母、数字、下划线和短横线")
    return value


def uuid_value(value):
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise ValidationError("request_id / event_id 必须是 UUID")


def light(value):
    object_value(value, "light")
    b = number(value.get("brightness"), 10, 100, "brightness")
    t = number(value.get("temperature"), 2200, 6500, "temperature")
    c = value.get("color")
    require(isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c), "color 必须是 #RRGGBB")
    return {"brightness": b, "temperature": t, "color": c.upper()}


def scope(value, wildcard=False):
    object_value(value, "scope")
    goal = value.get("goal")
    room = value.get("room")
    period = value.get("time_period")
    extra = {"*"} if wildcard else set()
    require(goal in GOALS | extra, "goal 无效")
    require(room in {"living", "study"} | extra, "room 无效")
    require(period in PERIODS | extra, "time_period 无效")
    return {"goal": goal, "room": room, "time_period": period}


def perception(value):
    object_value(value, "perception")
    request_id = uuid_value(value.get("request_id"))
    status = value.get("status")
    emotion = value.get("emotion")
    require(status in {"user_reported", "estimated", "uncertain"}, "status 无效")
    require(emotion in EMOTIONS | {None}, "emotion 无效")
    confidence = value.get("confidence")
    if status == "estimated":
        number(confidence, 0, 1, "confidence")
    else:
        require(confidence is None, "此 status 的 confidence 应为 null")
    require(status == "uncertain" or emotion is not None, "有效状态需要 emotion")
    activity = value.get("activity_level")
    require(activity in {"low", "medium", "high", None}, "activity_level 无效")
    sources = value.get("sources")
    require(isinstance(sources, list) and all(isinstance(x, str) and x in {"face", "voice", "transcript", "pose"} for x in sources), "sources 无效")
    return dict(request_id=request_id, emotion=emotion, status=status, confidence=confidence,
                activity_level=activity, sources=list(dict.fromkeys(sources)))


def decision_input(value):
    object_value(value, "request")
    context = object_value(value.get("context"), "context")
    current_scope = scope(dict(goal=value.get("goal"), room=context.get("room"), time_period=context.get("time_period")))
    return {
        "request_id": uuid_value(value.get("request_id")),
        "user_id": user_id(value.get("user_id")),
        "perception": perception(value.get("perception")),
        "scope": current_scope,
        "current_light": light(context.get("current_light")),
        "current_music": object_value(context.get("current_music", {}), "current_music"),
        "instruction": text(value.get("instruction", ""), "instruction", 500),
        "scene_reference_id": text(value.get("scene_reference_id", ""), "scene_reference_id", 100),
    }
