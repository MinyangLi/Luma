from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
import onnxruntime as ort

from . import config
from .contracts import Activity, Candidate
from .media import Frame

HSE_LABELS = ("angry", "disgust", "fear", "happy", "neutral", "sad", "surprise")
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
UPPER_BODY = (11, 12, 13, 14, 15, 16)


@dataclass
class PoseFrame:
    time: float
    center: np.ndarray
    width: float
    joints: np.ndarray
    visible: np.ndarray


@dataclass
class VisualResult:
    face: Candidate | None = None
    activity: Activity | None = None
    ambiguous: bool = False


def pose_frame(time: float, landmarks: list, w: int, h: int) -> PoseFrame | None:
    points = [landmarks[index] for index in UPPER_BODY]
    visible = np.array([
        min(point.visibility or 0, point.presence or 0) >= config.POSE_MIN_VISIBILITY
        and 0 <= point.x <= 1 and 0 <= point.y <= 1
        for point in points
    ])
    if not visible[:2].all():
        return None
    xy = np.array([(point.x * w, point.y * h) for point in points])
    center = (xy[0] + xy[1]) / 2
    width = float(np.linalg.norm(xy[1] - xy[0]))
    if width < config.POSE_MIN_SHOULDER_PIXELS:
        return None
    return PoseFrame(time, center, width, (xy[2:] - center) / width, visible[2:])


def activity_level(speeds: list[float]) -> Activity | None:
    if len(speeds) < config.POSE_MIN_PAIRS:
        return None
    median = float(np.median(speeds))
    if median >= config.POSE_HIGH_SPEED:
        return "high"
    if median >= config.POSE_MEDIUM_SPEED:
        return "medium"
    return "low"


def same_face(first: np.ndarray, second: np.ndarray) -> bool:
    first_center = first[:2] + first[2:4] / 2
    second_center = second[:2] + second[2:4] / 2
    scale = max(float(first[2:4].max()), float(second[2:4].max()))
    return float(np.linalg.norm(first_center - second_center)) <= 1.5 * scale


def face_matches_body(box: np.ndarray, landmarks: list, w: int, h: int) -> bool:
    nose = landmarks[0]
    x, y, width, height = box[:4]
    return bool(x - 0.25 * width <= nose.x * w <= x + 1.25 * width
                and y - 0.25 * height <= nose.y * h <= y + 1.25 * height)


def face_crop(frame: np.ndarray, box: np.ndarray) -> np.ndarray | None:
    h, w = frame.shape[:2]
    x, y, width, height = box[:4]
    x1, y1 = max(0, int(x)), max(0, int(y))
    x2, y2 = min(w, int(x + width)), min(h, int(y + height))
    if min(x2 - x1, y2 - y1) < config.FACE_MIN_PIXELS:
        return None
    crop = frame[y1:y2, x1:x2]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, (112, 112))
    if cv2.Laplacian(gray, cv2.CV_64F).var() < config.FACE_MIN_BLUR_VARIANCE:
        return None
    return crop


class VisionModels:
    def __init__(self, root: Path):
        cv2.setNumThreads(config.MODEL_THREADS)
        self.detector = cv2.FaceDetectorYN.create(
            str(root / config.FACE_DETECTOR), "", (320, 320), config.FACE_DETECTION_SCORE,
        )
        options = ort.SessionOptions()
        options.intra_op_num_threads = config.MODEL_THREADS
        options.inter_op_num_threads = 1
        self.face = ort.InferenceSession(
            str(root / config.FACE_MODEL), sess_options=options, providers=["CPUExecutionProvider"],
        )
        self.face_input = self.face.get_inputs()[0].name

        base = mp.tasks.BaseOptions
        vision = mp.tasks.vision
        self.pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=base(model_asset_path=str(root / config.POSE_MODEL), delegate=base.Delegate.CPU),
            running_mode=vision.RunningMode.IMAGE,
            num_poses=2,
        ))

    def close(self):
        self.pose.close()

    def face_probabilities(self, crop: np.ndarray) -> np.ndarray:
        rgb = cv2.cvtColor(cv2.resize(crop, (224, 224)), cv2.COLOR_BGR2RGB)
        pixels = ((rgb.astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)[None]
        logits = self.face.run(None, {self.face_input: pixels})[0][0]
        if logits.shape != (8,) or not np.isfinite(logits).all():
            raise ValueError("Invalid HSEmotion logits")
        probs = np.exp(logits - logits.max())
        probs /= probs.sum()
        return np.array([probs[0], probs[1] + probs[2], *probs[3:]])

    def analyze(self, frames: list[Frame]) -> VisualResult:
        targets = np.linspace(frames[0].time, frames[-1].time, num=config.FACE_SAMPLES)
        times = np.array([frame.time for frame in frames])
        sample = {int(np.abs(times - target).argmin()) for target in targets}
        crops = []
        speeds = []
        previous_face = None
        previous_pose = None
        confirmed_same_person = False
        for index, frame in enumerate(frames):
            h, w = frame.bgr.shape[:2]
            self.detector.setInputSize((w, h))
            _, detections = self.detector.detect(frame.bgr)
            boxes = [] if detections is None else [
                box for box in detections if min(box[2:4]) >= config.FACE_MIN_PIXELS
            ]
            rgb = cv2.cvtColor(frame.bgr, cv2.COLOR_BGR2RGB)
            poses = self.pose.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)).pose_landmarks
            if len(boxes) > 1 or len(poses) > 1:
                return VisualResult(ambiguous=True)
            box = boxes[0] if boxes else None
            if box is not None:
                if previous_face is not None and not same_face(previous_face, box):
                    return VisualResult(ambiguous=True)
                previous_face = box
                if index in sample and (crop := face_crop(frame.bgr, box)) is not None:
                    crops.append(crop)

            if box is not None and poses:
                if not face_matches_body(box, poses[0], w, h):
                    return VisualResult(ambiguous=True)
                confirmed_same_person = True

            current = pose_frame(frame.time, poses[0], w, h) if poses else None
            if current is None:
                continue
            if previous_pose is not None:
                scale = max(current.width, previous_pose.width)
                if np.linalg.norm(current.center - previous_pose.center) > 1.5 * scale:
                    return VisualResult(ambiguous=True)
                dt = current.time - previous_pose.time
                shared = current.visible & previous_pose.visible
                if 0 < dt <= config.POSE_MAX_GAP_SECONDS and shared.any():
                    distances = np.linalg.norm(current.joints[shared] - previous_pose.joints[shared], axis=1)
                    speeds.append(float(distances.mean() / dt))
            previous_pose = current

        activity = activity_level(speeds)
        if activity is not None and len(crops) >= config.FACE_MIN_COUNT and not confirmed_same_person:
            return VisualResult(ambiguous=True)
        face = None
        if len(crops) >= config.FACE_MIN_COUNT:
            average = np.mean([self.face_probabilities(crop) for crop in crops], axis=0)
            label = int(average.argmax())
            face = Candidate(HSE_LABELS[label], min(1.0, float(average[label])))
        return VisualResult(face, activity)
