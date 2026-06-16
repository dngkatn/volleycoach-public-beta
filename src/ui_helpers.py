from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path


def save_uploaded_file(uploaded_file, suffix: str = ".mp4") -> str:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix, prefix="volleycoach_upload_")
    tmp.write(uploaded_file.getbuffer())
    tmp.flush()
    tmp.close()
    return tmp.name


def cleanup_old_temp_files(max_age_hours: float = 6.0) -> None:
    """Best-effort cleanup for uploaded videos and analysis outputs.

    Public/free deployments should not keep user videos long-term. Streamlit reruns the
    script often, so this safely removes only old VolleyCoach temp files/folders.
    """
    temp_root = Path(tempfile.gettempdir())
    cutoff = time.time() - max(0.1, float(max_age_hours)) * 3600.0

    patterns = ["volleycoach_upload_*", "volleycoach_*"]
    for pattern in patterns:
        for path in temp_root.glob(pattern):
            try:
                if path.stat().st_mtime > cutoff:
                    continue
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    path.unlink(missing_ok=True)
            except Exception:
                # Never break the app because cleanup failed.
                pass


def remove_path(path: str | os.PathLike | None) -> None:
    if not path:
        return
    try:
        p = Path(path)
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            p.unlink(missing_ok=True)
    except Exception:
        pass


def format_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds or 0.0))
    m = int(seconds // 60)
    s = seconds - 60 * m
    if m > 0:
        return f"{m}분 {s:04.1f}초"
    return f"{s:.1f}초"


def format_time_en(seconds: float) -> str:
    seconds = max(0.0, float(seconds or 0.0))
    m = int(seconds // 60)
    s = seconds - 60 * m
    if m > 0:
        return f"{m} min {s:04.1f} sec"
    return f"{s:.1f} sec"


def format_time_bilingual(seconds: float) -> str:
    return f"{format_time(seconds)} / {format_time_en(seconds)}"
