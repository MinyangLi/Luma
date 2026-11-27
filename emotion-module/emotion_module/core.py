from contextlib import nullcontext
import logging
from pathlib import Path
from threading import Lock
from time import perf_counter

from . import config
from .contracts import AnalysisError, Candidate, Emotion, Activity, Result, Source, request_uuid
from .media import Clip, Decoder, check_file
from .prepare_models import ASSETS

logger = logging.getLogger("emotion_module")


def fuse(request_id: str, face: Candidate | None, voice: Candidate | None,
         transcript: Emotion | None, activity: Activity | None) -> Result:
    sources: list[Source] = []
    emotion = None
    confidence = None
    status = "uncertain"
    if transcript is not None:
        status = "user_reported"
        emotion = transcript
        sources.append("transcript")
    else:
        if face is not None and face.score < config.FACE_MIN_SCORE:
            face = None
        if voice is not None and voice.score < config.VOICE_MIN_SCORE:
            voice = None
        if face is not None:
            sources.append("face")
        if voice is not None:
            sources.append("voice")
        if face is not None and voice is not None:
            if face.emotion == voice.emotion:
                emotion = face.emotion
                confidence = 0.45 * face.score + 0.55 * voice.score
        elif candidate := face or voice:
            emotion, confidence = candidate.emotion, candidate.score
        if emotion is not None:
            status = "estimated"
    if activity is not None:
        sources.append("pose")
    return Result(request_id, emotion, status, confidence, activity, sources)


def candidate_state(candidate: Candidate | None, threshold: float) -> str:
    if candidate is None:
        return "no_signal"
    return "valid" if candidate.score >= threshold else "below_threshold"


class Analyzer:
    def __init__(self, decoder: Decoder):
        root = config.models_dir()
        missing = [name for name, _, size, _ in ASSETS
                   if not (path := root / name).is_file() or path.stat().st_size != size]
        if missing:
            raise AnalysisError("SERVICE_UNAVAILABLE",
                                f"模型缺失或大小不符。请运行 python -m emotion_module.prepare_models（{missing[0]}）")
        from .speech import SpeechModels
        from .vision import VisionModels

        self.decoder = decoder
        self.lock = Lock()
        self.speech = SpeechModels(root)
        self.vision = VisionModels(root)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self.vision.close()

    def infer(self, clip: Clip, states: dict[str, str]) -> tuple[
        Candidate | None, Candidate | None, Emotion | None, Activity | None
    ]:
        from .speech import speech_window

        states["face"] = states["pose"] = "running"
        visual = self.vision.analyze(clip.frames)
        states["face"] = candidate_state(visual.face, config.FACE_MIN_SCORE)
        states["pose"] = "valid" if visual.activity is not None else "no_signal"
        if visual.ambiguous:
            states["face"] = states["pose"] = "ambiguous"

        voice = transcript = None
        audio = speech_window(clip.pcm)
        if audio is None:
            states["voice"] = states["transcript"] = "skipped_no_speech"
        else:
            states["voice"] = "running"
            voice = self.speech.estimate_voice(audio)
            states["voice"] = ("abstained" if voice is None
                               else candidate_state(voice, config.VOICE_MIN_SCORE))
            states["transcript"] = "running"
            transcript = self.speech.extract_report(audio)
            states["transcript"] = "valid" if transcript is not None else "no_self_report"
        return visual.face, voice, transcript, visual.activity


def analyze_clip(path: Path | str, request_id: str, analyzer: Analyzer | None = None) -> Result:
    request_id = request_uuid(request_id)
    start = perf_counter()
    states = dict.fromkeys(("face", "voice", "transcript", "pose"), "pending")
    stage, error_code = "decode", None
    try:
        path = Path(path).resolve()
        check_file(path)
        decoder = analyzer.decoder if analyzer else Decoder()
        # The HTTP worker holds this lock across decode and inference, bounding frame
        # memory and serializing access to the OpenCV detector and FunASR caches.
        with analyzer.lock if analyzer else nullcontext():
            clip = decoder.decode(path)
            stage = "load"
            with nullcontext(analyzer) if analyzer else Analyzer(decoder) as active:
                stage = "infer"
                return fuse(request_id, *active.infer(clip, states))
    except AnalysisError as error:
        error_code = error.code
        raise
    except Exception as error:
        error_code = "SERVICE_UNAVAILABLE"
        for branch, state in states.items():
            if state == "running":
                states[branch] = "failed"
        logger.error("request_id=%s stage=%s error_type=%s", request_id, stage, type(error).__name__)
        if stage == "load":
            message = f"本地模型加载失败（{type(error).__name__}），请检查依赖和权重"
        else:
            message = f"本地处理不可用（{stage}: {type(error).__name__}）"
        raise AnalysisError(error_code, message) from error
    finally:
        logger.info("request_id=%s elapsed_ms=%.0f face=%s voice=%s transcript=%s pose=%s error=%s",
                    request_id, (perf_counter() - start) * 1000, *states.values(), error_code or "-")
