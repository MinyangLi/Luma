from pathlib import Path

import numpy as np
import webrtcvad

from . import config
from .contracts import Candidate
from .transcript import self_report

VOICE_LABELS = {
    "angry": "angry", "生气": "angry",
    "disgust": "disgust", "disgusted": "disgust", "厌恶": "disgust",
    "fear": "fear", "fearful": "fear", "恐惧": "fear",
    "happy": "happy", "开心": "happy",
    "neutral": "neutral", "中立": "neutral",
    "sad": "sad", "难过": "sad",
    "surprise": "surprise", "surprised": "surprise", "吃惊": "surprise", "惊讶": "surprise",
}
ABSTENTIONS = {"other", "其他", "unknown", "未知", "<unk>", "unk"}


def speech_window(pcm: bytes) -> np.ndarray | None:
    vad = webrtcvad.Vad(config.VAD_MODE)
    frame_bytes = 2 * config.AUDIO_RATE * config.VAD_FRAME_MS // 1000
    voiced = [
        start for start in range(0, len(pcm) - frame_bytes + 1, frame_bytes)
        if vad.is_speech(pcm[start:start + frame_bytes], config.AUDIO_RATE)
    ]
    if len(voiced) * config.VAD_FRAME_MS < config.VAD_MIN_SPEECH_MS:
        return None
    pad = 2 * config.AUDIO_RATE * config.VAD_PADDING_MS // 1000
    begin = max(0, voiced[0] - pad)
    end = min(len(pcm), voiced[-1] + frame_bytes + pad)
    return np.frombuffer(pcm[begin:end], dtype="<i2").astype(np.float32) / 32768.0


def voice_candidate(result: dict) -> Candidate | None:
    labels = result.get("labels", [])
    scores = np.asarray(result.get("scores", []), dtype=float)
    if not labels or scores.shape != (len(labels),) or not np.isfinite(scores).all():
        raise ValueError("Invalid emotion2vec scores")
    if scores.min() < 0 or scores.max() > 1:
        raise ValueError("emotion2vec scores outside probability range")
    index = int(scores.argmax())
    parts = {part.strip().casefold() for part in labels[index].replace("／", "/").split("/")}
    if parts & ABSTENTIONS:
        return None
    mapped = {VOICE_LABELS[part] for part in parts if part in VOICE_LABELS}
    if len(mapped) != 1:
        raise ValueError("Unexpected emotion2vec label")
    return Candidate(mapped.pop(), float(scores[index]))


class SpeechModels:
    def __init__(self, root: Path):
        from funasr import AutoModel

        options = {
            "device": "cpu", "ncpu": config.MODEL_THREADS, "disable_update": True,
            "disable_pbar": True, "trust_remote_code": False,
        }
        self.voice = AutoModel(model=str(root / config.VOICE_MODEL), **options)
        self.transcript = AutoModel(model=str(root / config.TRANSCRIPT_MODEL), **options)

    def estimate_voice(self, audio: np.ndarray) -> Candidate | None:
        result, = self.voice.generate(input=audio, granularity="utterance", extract_embedding=False)
        return voice_candidate(result)

    def extract_report(self, audio: np.ndarray):
        result, = self.transcript.generate(input=audio, language="zh", use_itn=True)
        return self_report(result["text"])
