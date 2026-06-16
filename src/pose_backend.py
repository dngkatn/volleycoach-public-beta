from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import urllib.request

import cv2
import numpy as np

Landmark = Dict[str, float]
Landmarks = Dict[str, Landmark]

# MediaPipe Pose landmark names. Keeping names instead of numeric indexes makes rule code easier to read.
MP_POSE_NAMES = [
    "nose", "left_eye_inner", "left_eye", "left_eye_outer", "right_eye_inner", "right_eye", "right_eye_outer",
    "left_ear", "right_ear", "mouth_left", "mouth_right", "left_shoulder", "right_shoulder", "left_elbow",
    "right_elbow", "left_wrist", "right_wrist", "left_pinky", "right_pinky", "left_index", "right_index",
    "left_thumb", "right_thumb", "left_hip", "right_hip", "left_knee", "right_knee", "left_ankle", "right_ankle",
    "left_heel", "right_heel", "left_foot_index", "right_foot_index"
]

POSE_CONNECTIONS = [
    ("left_shoulder", "right_shoulder"), ("left_shoulder", "left_elbow"), ("left_elbow", "left_wrist"),
    ("right_shoulder", "right_elbow"), ("right_elbow", "right_wrist"), ("left_shoulder", "left_hip"),
    ("right_shoulder", "right_hip"), ("left_hip", "right_hip"), ("left_hip", "left_knee"),
    ("left_knee", "left_ankle"), ("right_hip", "right_knee"), ("right_knee", "right_ankle"),
    ("left_ankle", "left_heel"), ("left_heel", "left_foot_index"), ("right_ankle", "right_heel"),
    ("right_heel", "right_foot_index")
]

POSE_TASK_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
)


@dataclass
class PoseFrame:
    frame_index: int
    time_sec: float  # source video timestamp, not review-video timestamp
    width: int
    height: int
    landmarks: Landmarks
    visibility_mean: float

    def get(self, name: str) -> Optional[Landmark]:
        return self.landmarks.get(name)


def import_mediapipe():
    try:
        import mediapipe as mp  # type: ignore
    except ImportError as exc:
        raise RuntimeError("mediapipe is not installed. Run: pip install mediapipe") from exc
    return mp


def _has_legacy_pose_api(mp) -> bool:
    return (
        hasattr(mp, "solutions")
        and hasattr(mp.solutions, "pose")
        and hasattr(mp.solutions.pose, "Pose")
    )


def _ensure_pose_task_model() -> str:
    """Return local MediaPipe Tasks pose model path, downloading on first run."""
    project_root = Path(__file__).resolve().parent.parent
    model_dir = project_root / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / "pose_landmarker_lite.task"

    if model_path.exists() and model_path.stat().st_size > 0:
        return str(model_path)

    tmp_path = model_path.with_suffix(".task.tmp")
    try:
        urllib.request.urlretrieve(POSE_TASK_MODEL_URL, tmp_path)
        tmp_path.replace(model_path)
    except Exception as exc:  # pragma: no cover - network/environment dependent
        raise RuntimeError(
            "MediaPipe Tasks model could not be downloaded automatically.\n\n"
            "Download this file manually:\n"
            f"{POSE_TASK_MODEL_URL}\n\n"
            "Save it here:\n"
            f"{model_path}\n\n"
            f"Original error: {exc}"
        ) from exc

    return str(model_path)


def _crop_frame(frame, crop_rect: Optional[Tuple[float, float, float, float]]):
    h, w = frame.shape[:2]
    if crop_rect is None:
        return frame, (0, 0, w, h)

    x0n, y0n, x1n, y1n = crop_rect
    x0 = max(0, min(w - 1, int(w * x0n)))
    y0 = max(0, min(h - 1, int(h * y0n)))
    x1 = max(x0 + 2, min(w, int(w * x1n)))
    y1 = max(y0 + 2, min(h, int(h * y1n)))
    return frame[y0:y1, x0:x1], (x0, y0, x1 - x0, y1 - y0)


def _safe_fps(cap: cv2.VideoCapture) -> float:
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    if fps <= 0.0 or fps > 240.0:
        return 30.0
    return fps


def _frame_time_sec(cap: cv2.VideoCapture, idx: int, fps: float) -> float:
    """Prefer real decoded frame timestamp; fallback to frame_index / fps."""
    pos_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
    if pos_msec is not None and pos_msec > 0:
        return float(pos_msec) / 1000.0
    return float(idx) / max(1e-6, float(fps))


def _landmarks_to_dict(raw_landmarks, x0: int, y0: int, rw: int, rh: int) -> Tuple[Landmarks, float]:
    landmarks: Landmarks = {}
    vis_sum = 0.0

    for name, lm in zip(MP_POSE_NAMES, raw_landmarks):
        visibility = getattr(lm, "visibility", getattr(lm, "presence", 1.0))
        visibility = float(visibility if visibility is not None else 1.0)
        x = x0 + float(lm.x) * rw
        y = y0 + float(lm.y) * rh
        z = float(getattr(lm, "z", 0.0) or 0.0)
        landmarks[name] = {"x": float(x), "y": float(y), "z": z, "visibility": visibility}
        vis_sum += visibility

    return landmarks, vis_sum / max(1, len(MP_POSE_NAMES))


def extract_first_frame(video_path: str, crop_rect: Optional[Tuple[float, float, float, float]] = None):
    cap = cv2.VideoCapture(video_path)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise ValueError("Cannot read video first frame.")
    if crop_rect:
        frame, _ = _crop_frame(frame, crop_rect)
    return frame


def extract_pose_sequence(
    video_path: str,
    sample_fps: float = 6.0,
    min_detection_confidence: float = 0.5,
    min_tracking_confidence: float = 0.5,
    crop_rect: Optional[Tuple[float, float, float, float]] = None,
    max_seconds: Optional[float] = None,
) -> Tuple[List[PoseFrame], Dict[str, float]]:
    """Extract a single-person pose sequence using MediaPipe.

    crop_rect is normalized as (x0, y0, x1, y1). Analysis runs on that region,
    but returned landmarks are mapped back to the original frame coordinate system.
    Supports both old mp.solutions.pose and newer MediaPipe Tasks API.
    """
    mp = import_mediapipe()
    if _has_legacy_pose_api(mp):
        return _extract_pose_sequence_legacy(
            video_path, sample_fps, min_detection_confidence, min_tracking_confidence, crop_rect, max_seconds
        )
    return _extract_pose_sequence_tasks(
        video_path, sample_fps, min_detection_confidence, min_tracking_confidence, crop_rect, max_seconds
    )


def _open_video_metadata(video_path: str, sample_fps: float):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")
    src_fps = _safe_fps(cap)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = frame_count / src_fps if frame_count else 0.0
    step = max(1, int(round(src_fps / max(0.5, sample_fps))))
    return cap, src_fps, width, height, frame_count, duration, step


def _extract_pose_sequence_legacy(
    video_path: str,
    sample_fps: float,
    min_detection_confidence: float,
    min_tracking_confidence: float,
    crop_rect: Optional[Tuple[float, float, float, float]],
    max_seconds: Optional[float],
) -> Tuple[List[PoseFrame], Dict[str, float]]:
    cap, src_fps, width, height, frame_count, duration, step = _open_video_metadata(video_path, sample_fps)

    mp = import_mediapipe()
    pose_frames: List[PoseFrame] = []
    processed = 0
    detected = 0
    last_time_sec = 0.0

    try:
        with mp.solutions.pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            smooth_landmarks=True,
            enable_segmentation=False,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        ) as pose:
            idx = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break

                time_sec = _frame_time_sec(cap, idx, src_fps)
                last_time_sec = max(last_time_sec, time_sec)
                if max_seconds is not None and time_sec > max_seconds:
                    break
                if idx % step != 0:
                    idx += 1
                    continue

                processed += 1
                roi, (x0, y0, rw, rh) = _crop_frame(frame, crop_rect)
                rgb = cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)
                rgb.flags.writeable = False
                result = pose.process(rgb)

                if result.pose_landmarks:
                    detected += 1
                    landmarks, visibility_mean = _landmarks_to_dict(result.pose_landmarks.landmark, x0, y0, rw, rh)
                    pose_frames.append(PoseFrame(idx, time_sec, width, height, landmarks, visibility_mean))
                idx += 1
    finally:
        cap.release()

    if last_time_sec > 0:
        duration = max(duration, last_time_sec)

    meta = {
        "fps": float(src_fps),
        "width": float(width),
        "height": float(height),
        "frame_count": float(frame_count),
        "duration_sec": float(duration),
        "sample_fps": float(src_fps / step),
        "sampled_frames": float(processed),
        "pose_frames": float(detected),
        "pose_detection_rate": float(detected / processed) if processed else 0.0,
        "pose_backend": "mediapipe_solutions_legacy",
    }
    return pose_frames, meta


def _extract_pose_sequence_tasks(
    video_path: str,
    sample_fps: float,
    min_detection_confidence: float,
    min_tracking_confidence: float,
    crop_rect: Optional[Tuple[float, float, float, float]],
    max_seconds: Optional[float],
) -> Tuple[List[PoseFrame], Dict[str, float]]:
    try:
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
    except Exception as exc:
        raise RuntimeError(
            "This mediapipe install has neither mp.solutions.pose nor Tasks API.\n"
            "Try:\n  pip uninstall -y mediapipe\n  pip install mediapipe"
        ) from exc

    cap, src_fps, width, height, frame_count, duration, step = _open_video_metadata(video_path, sample_fps)
    model_path = _ensure_pose_task_model()

    base_options = python.BaseOptions(model_asset_path=model_path)
    try:
        options = vision.PoseLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=min_detection_confidence,
            min_pose_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
    except TypeError:
        options = vision.PoseLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )

    pose_frames: List[PoseFrame] = []
    processed = 0
    detected = 0
    last_time_sec = 0.0
    last_timestamp_ms = -1

    mp = import_mediapipe()

    try:
        with vision.PoseLandmarker.create_from_options(options) as landmarker:
            idx = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break

                time_sec = _frame_time_sec(cap, idx, src_fps)
                last_time_sec = max(last_time_sec, time_sec)
                if max_seconds is not None and time_sec > max_seconds:
                    break
                if idx % step != 0:
                    idx += 1
                    continue

                processed += 1
                roi, (x0, y0, rw, rh) = _crop_frame(frame, crop_rect)
                rgb = cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)
                rgb = np.ascontiguousarray(rgb)
                timestamp_ms = int(round(time_sec * 1000.0))
                if timestamp_ms <= last_timestamp_ms:
                    timestamp_ms = last_timestamp_ms + max(1, int(round(1000.0 / max(0.5, sample_fps))))
                last_timestamp_ms = timestamp_ms

                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                result = landmarker.detect_for_video(mp_image, timestamp_ms)

                if result.pose_landmarks and len(result.pose_landmarks) > 0:
                    detected += 1
                    landmarks, visibility_mean = _landmarks_to_dict(result.pose_landmarks[0], x0, y0, rw, rh)
                    pose_frames.append(PoseFrame(idx, time_sec, width, height, landmarks, visibility_mean))
                idx += 1
    finally:
        cap.release()

    if last_time_sec > 0:
        duration = max(duration, last_time_sec)

    meta = {
        "fps": float(src_fps),
        "width": float(width),
        "height": float(height),
        "frame_count": float(frame_count),
        "duration_sec": float(duration),
        "sample_fps": float(src_fps / step),
        "sampled_frames": float(processed),
        "pose_frames": float(detected),
        "pose_detection_rate": float(detected / processed) if processed else 0.0,
        "pose_backend": "mediapipe_tasks",
        "pose_model": model_path,
    }
    return pose_frames, meta


def draw_pose(frame, pose_frame: PoseFrame, color=(30, 220, 80), line_color=(80, 180, 255)):
    for a, b in POSE_CONNECTIONS:
        pa = pose_frame.landmarks.get(a)
        pb = pose_frame.landmarks.get(b)
        if not pa or not pb:
            continue
        if pa.get("visibility", 0.0) < 0.35 or pb.get("visibility", 0.0) < 0.35:
            continue
        cv2.line(frame, (int(pa["x"]), int(pa["y"])), (int(pb["x"]), int(pb["y"])), line_color, 2, cv2.LINE_AA)
    for _, p in pose_frame.landmarks.items():
        if p.get("visibility", 0.0) >= 0.35:
            cv2.circle(frame, (int(p["x"]), int(p["y"])), 3, color, -1, cv2.LINE_AA)
    return frame
