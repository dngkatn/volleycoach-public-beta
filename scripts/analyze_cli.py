from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.pipeline import analyze_video_file


def main():
    parser = argparse.ArgumentParser(description="Analyze a volleyball video and produce feedback artifacts.")
    parser.add_argument("video", help="Input video path")
    parser.add_argument("--out", default="outputs/cli_run", help="Output directory")
    parser.add_argument("--skill", default="serve", choices=["serve", "receive", "spike", "movement", "combined"])
    parser.add_argument("--handedness", default="right", choices=["right", "left"])
    parser.add_argument("--sample-fps", type=float, default=6.0)
    parser.add_argument("--max-seconds", type=float, default=0.0)
    parser.add_argument("--crop", default=None, help="Normalized crop x0,y0,x1,y1. Example: 0.2,0.0,0.8,1.0")
    args = parser.parse_args()

    crop = None
    if args.crop:
        vals = [float(v.strip()) for v in args.crop.split(",")]
        if len(vals) != 4:
            raise ValueError("--crop must have four comma-separated values: x0,y0,x1,y1")
        crop = tuple(vals)

    report = analyze_video_file(
        args.video,
        args.out,
        skill=args.skill,
        handedness=args.handedness,
        sample_fps=args.sample_fps,
        crop_rect=crop,
        max_seconds=args.max_seconds if args.max_seconds > 0 else None,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
