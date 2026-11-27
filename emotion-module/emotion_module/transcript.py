import re
import unicodedata

from .contracts import Emotion

EXPRESSIONS: dict[Emotion, tuple[str, ...]] = {
    "happy": ("开心", "高兴", "快乐", "愉快"),
    "neutral": ("平静", "冷静"),
    "sad": ("难过", "伤心", "悲伤", "心情低落", "沮丧"),
    "angry": ("生气", "愤怒", "气愤", "恼火"),
    "fear": ("害怕", "恐惧"),
    "surprise": ("惊讶", "吃惊", "意外", "惊奇"),
    "disgust": ("厌恶", "反感"),
}
LABELS = {word: label for label, words in EXPRESSIONS.items() for word in words}
STATE = re.compile(
    r"我(?:本人)?(?:今天|现在|此刻|这会儿|目前)?(?:的?心情)?"
    r"(?:就是|是|觉得|感觉|感到)?"
    r"(?:非常|特别|真的|确实|实在|有一点儿?|有点儿?|稍微|很|挺|太|真|比较)*"
    "(" + "|".join(LABELS) + ")"
    r"(?:的)?(?:啊|呀|呢|哦|了)?"
)
CONTROL_TAG = re.compile(r"<\|[^<>]*\|>")
PUNCTUATION = re.compile(r"[，,。.!！；;、]+")


def self_report(text: str) -> Emotion | None:
    """Accept explicit independent clauses from a small Mandarin allowlist."""
    text = unicodedata.normalize("NFKC", CONTROL_TAG.sub("", text))
    text = re.sub(r"\s+", "", text)
    # Preserve quotes, question marks and colons so they cannot turn into an assertion.
    labels = set()
    for clause in filter(None, PUNCTUATION.split(text)):
        match = STATE.fullmatch(clause)
        if match is None:
            return None
        labels.add(LABELS[match[1]])
    return next(iter(labels)) if len(labels) == 1 else None
