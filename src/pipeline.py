from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .analysis import analyze_pose_frames
from .pose_backend import PoseFrame, extract_pose_sequence
from .visualize import annotate_video


def _nearest_pose_index(source_times: List[float], source_time: float) -> int:
    best_i = 0
    best_diff = float("inf")
    for i, t in enumerate(source_times):
        diff = abs(float(t) - float(source_time))
        if diff < best_diff:
            best_i = i
            best_diff = diff
    return best_i


def attach_review_timestamps(report: Dict, pose_frames: List[PoseFrame], review_fps: float) -> Dict:
    """Make UI feedback times match the sampled review video timeline.

    The review MP4 intentionally contains only frames where a pose was detected.
    Therefore the clickable/user-facing time should be the review-video time.

    We keep the original/source timestamp as source_time_sec for debugging/reference.
    """
    if not pose_frames:
        return report

    source_times = [float(pf.time_sec) for pf in pose_frames]
    review_fps = max(0.5, float(review_fps or 6.0))

    def patch_item(item: Dict) -> Dict:
        source_time = float(item.get("source_time_sec", item.get("time_sec", 0.0)) or 0.0)
        pose_i = _nearest_pose_index(source_times, source_time)
        pf = pose_frames[pose_i]
        item["source_time_sec"] = source_time
        item["source_frame_index"] = int(pf.frame_index)
        item["review_frame_index"] = int(pose_i)
        item["review_time_sec"] = float(pose_i) / review_fps
        # Existing UI code reads time_sec, so make it point to review time.
        item["time_sec"] = item["review_time_sec"]
        return item

    for item in report.get("feedback", []):
        patch_item(item)

    for item in report.get("summary", {}).get("top_priorities", []):
        patch_item(item)

    report.setdefault("video_meta", {})
    report["video_meta"]["time_mode"] = "review_video"
    report["video_meta"]["review_fps"] = float(review_fps)
    report["video_meta"]["review_frame_count"] = float(len(pose_frames))
    report["video_meta"]["review_duration_sec"] = float(len(pose_frames)) / review_fps

    return report


def analyze_video_file(
    video_path: str,
    out_dir: str,
    skill: str = "serve",
    handedness: str = "right",
    sample_fps: float = 6.0,
    min_confidence: float = 0.5,
    crop_rect: Optional[Tuple[float, float, float, float]] = None,
    max_seconds: Optional[float] = None,
) -> Dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    pose_frames, meta = extract_pose_sequence(
        video_path,
        sample_fps=sample_fps,
        min_detection_confidence=min_confidence,
        min_tracking_confidence=min_confidence,
        crop_rect=crop_rect,
        max_seconds=max_seconds,
    )

    report = analyze_pose_frames(pose_frames, meta, skill=skill, handedness=handedness)

    review_fps = float(meta.get("sample_fps", sample_fps) or sample_fps or 6.0)
    report = attach_review_timestamps(report, pose_frames, review_fps=review_fps)

    annotated_path = None
    if pose_frames:
        annotated_path = str(out / "annotated_review.mp4")
        annotate_video(video_path, annotated_path, pose_frames, report, crop_rect=crop_rect)

    report_path = out / "analysis_report.json"
    report["artifacts"] = {
        "report_json": str(report_path),
        "annotated_video": annotated_path,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
