import os
from pathlib import Path

MAX_BYTES = 20 * 1024 * 1024
MIN_SECONDS = 2
MAX_SECONDS = 10
DECODE_TIMEOUT = 45
VIDEO_FPS = 10
FRAME_SIZE = 640
AUDIO_RATE = 16_000

FACE_SAMPLES = 8
FACE_MIN_COUNT = 3
FACE_MIN_PIXELS = 40
FACE_MIN_BLUR_VARIANCE = 45.0
FACE_DETECTION_SCORE = 0.75
FACE_MIN_SCORE = 0.55
VOICE_MIN_SCORE = 0.55
VAD_MODE = 2
VAD_FRAME_MS = 30
VAD_MIN_SPEECH_MS = 450
VAD_PADDING_MS = 150

POSE_MIN_VISIBILITY = 0.60
POSE_MIN_SHOULDER_PIXELS = 24
POSE_MAX_GAP_SECONDS = 0.35
POSE_MIN_PAIRS = 4
POSE_MEDIUM_SPEED = 0.35
POSE_HIGH_SPEED = 1.2
MODEL_THREADS = 4

FACE_MODEL = "enet_b0_8_best_vgaf.onnx"
FACE_DETECTOR = "face_detection_yunet_2023mar.onnx"
POSE_MODEL = "pose_landmarker_lite.task"
VOICE_MODEL = "emotion2vec_plus_base"
TRANSCRIPT_MODEL = "SenseVoiceSmall"


def models_dir() -> Path:
    default = Path(__file__).resolve().parent.parent / "models"
    return Path(os.environ.get("EMOTION_MODELS_DIR", default)).expanduser().resolve()
