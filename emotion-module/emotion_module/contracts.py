from dataclasses import asdict, dataclass
from typing import Literal
from uuid import UUID

Emotion = Literal["happy", "neutral", "sad", "angry", "fear", "surprise", "disgust"]
Activity = Literal["low", "medium", "high"]
Status = Literal["user_reported", "estimated", "uncertain"]
Source = Literal["face", "voice", "transcript", "pose"]

ERROR_STATUS = {
    "INVALID_REQUEST": 400,
    "FILE_TOO_LARGE": 413,
    "UNSUPPORTED_FORMAT": 415,
    "INVALID_CLIP": 422,
    "SERVICE_UNAVAILABLE": 503,
}


class AnalysisError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.status = ERROR_STATUS[code]

    def payload(self, request_id: str | None) -> dict:
        return {"request_id": request_id, "error": {"code": self.code, "message": str(self)}}


def request_uuid(value: object) -> str:
    if not isinstance(value, str) or not value:
        raise AnalysisError("INVALID_REQUEST", "缺少 request_id")
    try:
        UUID(value)
    except ValueError as error:
        raise AnalysisError("INVALID_REQUEST", "request_id 必须是 UUID") from error
    return value


@dataclass(frozen=True)
class Candidate:
    emotion: Emotion
    score: float


@dataclass(frozen=True)
class Result:
    request_id: str
    emotion: Emotion | None
    status: Status
    confidence: float | None
    activity_level: Activity | None
    sources: list[Source]

    def payload(self) -> dict:
        return asdict(self)
