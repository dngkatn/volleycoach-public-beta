from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import shutil
import subprocess

import cv2

from .pose_backend import PoseFrame, draw_pose


def _nearest_pose_map(frames: List[PoseFrame]) -> Dict[int, PoseFrame]:
    return {f.frame_index: f for f in frames}


def _active_feedback(report: Dict, review_time_sec: float, window_sec: float = 0.45) -> List[Dict]:
    items = []
    for item in report.get("feedback", []):
        if abs(float(item.get("review_time_sec", item.get("time_sec", -999))) - review_time_sec) <= window_sec:
            items.append(item)
    return sorted(items, key=lambda x: {"high": 0, "medium": 1, "low": 2}.get(x.get("severity"), 3))[:2]


def _format_mmss(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    m = int(seconds // 60)
    s = seconds - m * 60
    return f"{m:02d}:{s:04.1f}"


def annotate_video(
    input_path: str,
    output_path: str,
    pose_frames: List[PoseFrame],
    report: Dict,
    crop_rect: Optional[Tuple[float, float, float, float]] = None,
    max_width: int = 960,
) -> str:
    """Create a sampled MP4 review video with skeleton and feedback overlays.

    This intentionally writes only pose-detected sampled frames. The result is not the
    full source video; it is a compact review clip. Feedback times in the app are aligned
    to this review clip timeline.
    """
    if not pose_frames:
        raise ValueError("No pose frames available to annotate.")

    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {input_path}")

    review_fps = float(report.get("video_meta", {}).get("review_fps", report.get("video_meta", {}).get("sample_fps", 6.0)) or 6.0)
    review_fps = max(0.5, review_fps)

    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or pose_frames[0].width)
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or pose_frames[0].height)

    if crop_rect is not None:
        x0n, y0n, x1n, y1n = crop_rect
        x0 = max(0, min(src_w - 1, int(src_w * x0n)))
        y0 = max(0, min(src_h - 1, int(src_h * y0n)))
        x1 = max(x0 + 2, min(src_w, int(src_w * x1n)))
        y1 = max(y0 + 2, min(src_h, int(src_h * y1n)))
        out_w, out_h = max(2, x1 - x0), max(2, y1 - y0)
    else:
        x0, y0, x1, y1 = 0, 0, src_w, src_h
        out_w, out_h = src_w, src_h

    scale = min(1.0, max_width / max(1, out_w))
    wr, hr = int(out_w * scale), int(out_h * scale)

    output_path_obj = Path(output_path)
    tmp_path = str(output_path_obj.with_suffix(".raw.mp4"))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(tmp_path, fourcc, review_fps, (wr, hr))

    pose_by_index = _nearest_pose_map(pose_frames)
    target_indices = set(pose_by_index.keys())

    issue_count = report.get("summary", {}).get("issue_count", 0)
    score = report.get("summary", {}).get("score", "-")
    qlabel = report.get("quality", {}).get("label_en", report.get("quality", {}).get("label", "-"))

    idx = 0
    review_idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        if idx not in target_indices:
            idx += 1
            continue

        pose = pose_by_index[idx]
        review_time_sec = review_idx / review_fps
        source_time_sec = float(pose.time_sec)

        # Draw in original coordinates first, then crop/resize.
        frame = draw_pose(frame, pose)
        active = _active_feedback(report, review_time_sec)

        box_h = 136 + 42 * len(active)
        cv2.rectangle(frame, (12, 12), (min(src_w - 12, 760), box_h), (0, 0, 0), -1)
        cv2.putText(
            frame,
            f"VolleyCoach Review | score {score}/100 | quality {qlabel} | issues {issue_count}",
            (24, 42),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.66,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"Review {_format_mmss(review_time_sec)} | Source approx {_format_mmss(source_time_sec)}",
            (24, 76),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.60,
            (210, 230, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            "Timeline feedback uses REVIEW time",
            (24, 108),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (190, 255, 190),
            2,
            cv2.LINE_AA,
        )

        y = 142
        for item in active:
            sev = item.get("severity", "low")
            prefix = {"high": "HIGH", "medium": "MED", "low": "LOW"}.get(sev, "INFO")
            text = f"{prefix}: {item.get('title_en', item.get('title', ''))[:52]}"
            cv2.putText(frame, text, (24, y), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (70, 220, 255), 2, cv2.LINE_AA)
            y += 38

        out = frame[y0:y1, x0:x1]
        if scale != 1.0:
            out = cv2.resize(out, (wr, hr), interpolation=cv2.INTER_AREA)
        writer.write(out)

        idx += 1
        review_idx += 1

    writer.release()
    cap.release()

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        cmd = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            tmp_path,
            "-vcodec",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            output_path,
        ]
        try:
            subprocess.run(cmd, check=True)
            Path(tmp_path).unlink(missing_ok=True)
        except Exception:
            Path(tmp_path).replace(output_path)
    else:
        Path(tmp_path).replace(output_path)

    return output_path
