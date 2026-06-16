from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

import cv2
import pandas as pd
import streamlit as st

from src.i18n import block_html, inline_label, skill_label
from src.pipeline import analyze_video_file
from src.pose_backend import extract_first_frame
from src.ui_helpers import cleanup_old_temp_files, format_time, format_time_bilingual, format_time_en, save_uploaded_file

st.set_page_config(page_title="VolleyCoach MVP", page_icon="🏐", layout="wide")

st.markdown("""
<style>
.main .block-container { padding-top: 1.2rem; }
.metric-card { border: 1px solid #e6e6e6; padding: 1rem; border-radius: 12px; background: #fafafa; }
.small-muted { color: #666; font-size: 0.92rem; }
.en-line { color: #666; font-size: 0.92em; }
.issue-high { color: #b00020; font-weight: 700; }
.issue-medium { color: #b35c00; font-weight: 700; }
.issue-low { color: #555; font-weight: 700; }
</style>
""", unsafe_allow_html=True)


def h3(ko: str, en: str):
    st.markdown(block_html(ko, en, tag="h3"), unsafe_allow_html=True)


def h4(ko: str, en: str):
    st.markdown(block_html(ko, en, tag="h4"), unsafe_allow_html=True)


def cap_bi(ko: str, en: str):
    if ko and en:
        st.markdown(f"<div class='small-muted'>{ko}<br><span class='en-line'>{en}</span></div>", unsafe_allow_html=True)
    elif ko:
        st.markdown(f"<div class='small-muted'>{ko}</div>", unsafe_allow_html=True)
    elif en:
        st.markdown(f"<div class='small-muted'><span class='en-line'>{en}</span></div>", unsafe_allow_html=True)


def info_bi(ko: str, en: str):
    st.info(f"{ko}\n\n{en}")


def warn_bi(ko: str, en: str):
    st.warning(f"{ko}\n\n{en}")


def error_bi(ko: str, en: str):
    st.error(f"{ko}\n\n{en}")


def _get_env_int(name: str, default: int) -> int:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


ACCESS_CODE = os.getenv("VOLLEYCOACH_ACCESS_CODE", "").strip()
MAX_UPLOAD_MB = _get_env_int("VOLLEYCOACH_MAX_UPLOAD_MB", 200)
MAX_ANALYSIS_SECONDS = _get_env_int("VOLLEYCOACH_MAX_ANALYSIS_SECONDS", 60)
CLEANUP_HOURS = _get_env_int("VOLLEYCOACH_CLEANUP_HOURS", 6)
PUBLIC_MODE = os.getenv("VOLLEYCOACH_PUBLIC_MODE", "1").strip().lower() not in {"0", "false", "no"}

cleanup_old_temp_files(max_age_hours=float(CLEANUP_HOURS))

st.title("🏐 VolleyCoach MVP")
cap_bi(
    "배구 클럽 회원 영상 업로드 → 포즈 추적 → 분석 리뷰 영상 → 리뷰 타임라인 피드백/JSON 리포트 생성",
    "Upload a volleyball club video → pose tracking → review video → review-timeline feedback and JSON report",
)

if ACCESS_CODE:
    if "access_ok" not in st.session_state:
        st.session_state["access_ok"] = False

    if not st.session_state["access_ok"]:
        h3("접근 코드", "Access code")
        code = st.text_input(inline_label("클럽/테스트용 접근 코드를 입력하세요", "Enter the club/test access code"), type="password")
        if st.button(inline_label("입장", "Enter"), type="primary"):
            if code == ACCESS_CODE:
                st.session_state["access_ok"] = True
                st.rerun()
            else:
                error_bi("접근 코드가 맞지 않습니다.", "The access code is incorrect.")
        st.stop()

with st.expander(inline_label("이용 전 안내", "Before using this app"), expanded=True):
    st.markdown(
        f"""
- 이 앱은 **배구 자세 참고용 분석 도구**입니다. 전문 코치의 판단을 대체하지 않습니다.  
  This app is a **training reference tool for volleyball posture**. It does not replace a real coach.
- 다른 사람이 나온 영상을 업로드할 경우, 반드시 해당 사람의 동의를 받은 영상만 사용하세요.  
  If other people are visible in the video, only upload it when you have their permission.
- 영상과 분석 결과는 서버에 장기 보관하지 않도록 설계되어 있으며, 오래된 임시 파일은 자동 정리됩니다.  
  Videos and results are not designed for long-term storage. Old temporary files are cleaned automatically.
- 무료 공개 모드에서는 서버 보호를 위해 업로드는 최대 **{MAX_UPLOAD_MB}MB**, 분석 길이는 최대 **{MAX_ANALYSIS_SECONDS if MAX_ANALYSIS_SECONDS > 0 else '무제한'}초**로 제한됩니다.  
  In public/free mode, uploads are limited to **{MAX_UPLOAD_MB}MB**, and analysis length is limited to **{MAX_ANALYSIS_SECONDS if MAX_ANALYSIS_SECONDS > 0 else 'unlimited'} seconds**.
"""
    )

with st.sidebar:
    st.header(inline_label("분석 설정", "Analysis settings"))
    skill = st.selectbox(
        inline_label("분석 동작", "Skill to analyze"),
        options=["serve", "receive", "spike", "movement", "combined"],
        format_func=skill_label,
        index=0,
    )
    handedness = st.radio(
        inline_label("주 사용 손", "Dominant hand"),
        ["right", "left"],
        format_func=lambda x: inline_label("오른손", "Right") if x == "right" else inline_label("왼손", "Left"),
        horizontal=True,
    )

    fps_max = 6 if PUBLIC_MODE else 12
    fps_default = 4 if PUBLIC_MODE else 6
    sample_fps = st.slider(
        inline_label("분석 FPS", "Analysis FPS"),
        min_value=3,
        max_value=fps_max,
        value=fps_default,
        help="무료 공개 모드에서는 서버 보호를 위해 3~6fps를 권장합니다. / In public/free mode, 3–6 fps is recommended to protect the server.",
    )
    min_conf = st.slider(inline_label("포즈 감지 신뢰도", "Pose detection confidence"), min_value=0.30, max_value=0.80, value=0.50, step=0.05)

    if MAX_ANALYSIS_SECONDS > 0:
        max_seconds = st.number_input(
            inline_label("최대 분석 길이(초)", "Maximum analysis length (seconds)"),
            min_value=5,
            max_value=MAX_ANALYSIS_SECONDS,
            value=min(60, MAX_ANALYSIS_SECONDS),
            help="무료 공개 모드에서는 긴 영상도 이 길이까지만 분석합니다. / In public/free mode, even longer videos are analyzed only up to this length.",
        )
    else:
        max_seconds = st.number_input(inline_label("최대 분석 길이(초, 0이면 전체)", "Maximum analysis length (seconds, 0 = full video)"), min_value=0, max_value=600, value=0)

    st.divider()
    st.markdown(f"**{inline_label('선수 선택용 크롭', 'Crop for selecting the player')}**")
    st.caption("여러 명이 나오면 분석할 선수가 들어오도록 화면을 좁히세요. / If multiple players are visible, narrow the view so the target player is inside the crop.")
    crop_left = st.slider(inline_label("왼쪽 자르기 %", "Crop left %"), 0, 80, 0)
    crop_right = st.slider(inline_label("오른쪽 끝 %", "Right edge %"), 20, 100, 100)
    crop_top = st.slider(inline_label("위쪽 자르기 %", "Crop top %"), 0, 80, 0)
    crop_bottom = st.slider(inline_label("아래쪽 끝 %", "Bottom edge %"), 20, 100, 100)


def _video_duration_sec(path: str) -> Optional[float]:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return None
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
    cap.release()
    if fps <= 0 or frames <= 0:
        return None
    return frames / fps


uploaded = st.file_uploader(
    inline_label(f"회원 영상을 업로드하세요. 최대 {MAX_UPLOAD_MB}MB", f"Upload a member video. Max {MAX_UPLOAD_MB}MB"),
    type=["mp4", "mov", "m4v", "avi"],
    accept_multiple_files=False,
)

if uploaded is None:
    info_bi(
        "왼쪽 설정은 기본값으로 두고, 먼저 서브 영상 하나를 업로드해서 테스트하면 됩니다.",
        "You can leave the settings on the left as default and test with one serve video first.",
    )
    st.markdown("""
### 첫 버전에서 가능한 분석  
### What this first version can analyze

- **서브 / Serve**: 준비 자세, 임팩트 팔꿈치, 임팩트 높이, 몸 기울기, 팔로우스루  
  Ready stance, elbow at contact, contact height, body tilt, follow-through
- **리시브/디그 / Receive/Dig**: 자세 높이, 발 간격, 플랫폼 준비, 중심 기울기  
  Stance height, foot width, platform readiness, body-center tilt
- **스파이크 / Spike**: 점프 전 로딩, 팔 스윙, 착지 무릎 정렬  
  Pre-jump loading, arm swing, knee alignment on landing
- **이동/복귀 / Movement/Recovery**: 전체 이동 방향성, 복귀 부족 힌트  
  Overall movement direction and recovery hints

정확도는 촬영 각도에 영향을 받습니다. 전신이 보이고 한 명이 크게 잡힌 영상일수록 좋습니다.  
Accuracy depends on the camera angle. The app works best when the full body is visible and one player is clearly framed.
""")
    st.stop()

if uploaded.size > MAX_UPLOAD_MB * 1024 * 1024:
    error_bi(
        f"업로드 파일이 너무 큽니다. 현재 파일: {uploaded.size / 1024 / 1024:.1f}MB / 제한: {MAX_UPLOAD_MB}MB",
        f"The uploaded file is too large. Current file: {uploaded.size / 1024 / 1024:.1f}MB / Limit: {MAX_UPLOAD_MB}MB",
    )
    st.stop()

suffix = Path(uploaded.name).suffix or ".mp4"
video_path = save_uploaded_file(uploaded, suffix=suffix)

source_duration = _video_duration_sec(video_path)
if source_duration is not None:
    cap_bi(f"업로드 영상 길이: {format_time(source_duration)}", f"Uploaded video length: {format_time_en(source_duration)}")
    if MAX_ANALYSIS_SECONDS > 0 and source_duration > float(max_seconds):
        warn_bi(
            f"무료 공개 모드에서는 앞부분 {format_time(float(max_seconds))}까지만 분석합니다. 원본 전체 영상은 업로드되어도 전체 분석하지 않습니다.",
            f"In public/free mode, only the first {format_time_en(float(max_seconds))} will be analyzed. The full source video may be uploaded, but it will not be fully analyzed.",
        )

crop_rect = (crop_left / 100.0, crop_top / 100.0, crop_right / 100.0, crop_bottom / 100.0)
if crop_rect == (0.0, 0.0, 1.0, 1.0):
    crop_rect = None

col1, col2 = st.columns([1, 1])
with col1:
    h3("원본 영상", "Source video")
    st.video(video_path)
with col2:
    h3("분석 영역 미리보기", "Analysis area preview")
    try:
        frame = extract_first_frame(video_path, crop_rect=crop_rect)
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        st.image(frame_rgb, use_container_width=True)
    except Exception as exc:
        warn_bi(f"첫 프레임을 읽지 못했습니다: {exc}", f"Could not read the first frame: {exc}")

if st.button(inline_label("분석 시작", "Start analysis"), type="primary", use_container_width=True):
    out_dir = tempfile.mkdtemp(prefix="volleycoach_")
    with st.spinner("포즈를 추적하고 피드백을 생성하는 중입니다... / Tracking pose and generating feedback..."):
        try:
            effective_max_seconds = float(max_seconds) if max_seconds else None
            if MAX_ANALYSIS_SECONDS > 0:
                effective_max_seconds = min(float(max_seconds), float(MAX_ANALYSIS_SECONDS))

            report = analyze_video_file(
                video_path=video_path,
                out_dir=out_dir,
                skill=skill,
                handedness=handedness,
                sample_fps=float(sample_fps),
                min_confidence=float(min_conf),
                crop_rect=crop_rect,
                max_seconds=effective_max_seconds,
            )
            report.setdefault("video_meta", {})
            report["video_meta"]["public_max_upload_mb"] = float(MAX_UPLOAD_MB)
            report["video_meta"]["public_max_analysis_seconds"] = float(MAX_ANALYSIS_SECONDS)
        except Exception as exc:
            error_bi("분석 중 오류가 발생했습니다.", "An error occurred during analysis.")
            st.exception(exc)
            st.stop()

    st.success("분석 완료 / Analysis complete")
    st.session_state["last_report"] = report

if "last_report" in st.session_state:
    report = st.session_state["last_report"]
    st.divider()
    h3("분석 결과", "Analysis results")

    meta = report.get("video_meta", {})
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric(inline_label("점수", "Score"), f"{report['summary']['score']} / 100")
    m2.metric(inline_label("문제 수", "Issues"), report['summary']['issue_count'])
    q_label = report['quality'].get('label', '-')
    q_label_en = report['quality'].get('label_en', '-')
    m3.metric(inline_label("분석 정확도", "Analysis quality"), f"{q_label} / {q_label_en}")
    m4.metric(inline_label("포즈 감지율", "Pose detection rate"), f"{report['quality']['pose_detection_rate']*100:.1f}%")
    m5.metric(inline_label("리뷰 영상 길이", "Review video length"), format_time_bilingual(meta.get("review_duration_sec", 0.0)))

    cap_bi(
        "피드백 시간은 원본 영상 시간이 아니라 분석 리뷰 영상의 재생 시간 기준입니다. 원본 시간은 참고용으로만 같이 저장됩니다.",
        "Feedback time is based on the review video playback time, not the source video time. Source time is stored only as a rough reference.",
    )

    reasons = report["quality"].get("reasons", [])
    reasons_en = report["quality"].get("reasons_en", [])
    for idx, reason in enumerate(reasons):
        reason_en = reasons_en[idx] if idx < len(reasons_en) else "Please review the tracking quality."
        cap_bi(f"- {reason}", f"- {reason_en}")

    artifacts = report.get("artifacts", {})
    annotated = artifacts.get("annotated_video")
    if annotated and Path(annotated).exists():
        h3("분석 리뷰 영상", "Analysis review video")
        cap_bi(
            "원본 전체 영상이 아니라, 포즈가 감지된 샘플 프레임만 모은 리뷰 영상입니다. 아래 타임라인 피드백은 이 리뷰 영상 시간과 맞습니다.",
            "This is not the full source video. It is a compact review video made from sampled frames where pose was detected. The timeline feedback below matches this review video time.",
        )
        st.video(annotated)
        st.download_button(
            inline_label("분석 리뷰 영상 다운로드", "Download analysis review video"),
            data=Path(annotated).read_bytes(),
            file_name="volleycoach_review.mp4",
            mime="video/mp4",
        )

    h3("가장 먼저 고칠 점", "Top priorities")
    priorities = report["summary"].get("top_priorities", [])
    if priorities:
        for i, item in enumerate(priorities, start=1):
            review_t_ko = format_time(item.get("review_time_sec", item.get("time_sec", 0.0)))
            review_t_en = format_time_en(item.get("review_time_sec", item.get("time_sec", 0.0)))
            src_t_ko = format_time(item.get("source_time_sec", 0.0)) if item.get("source_time_sec") is not None else "-"
            src_t_en = format_time_en(item.get("source_time_sec", 0.0)) if item.get("source_time_sec") is not None else "-"
            st.markdown(f"**{i}. 리뷰 {review_t_ko} — {item['title']}**  ")
            st.markdown(f"**Review {review_t_en} — {item.get('title_en', '')}**")
            st.write(item["message"])
            cap_bi("", item.get("message_en", ""))
            cap_bi(f"교정: {item['correction']}  ·  원본 참고: {src_t_ko}", f"Correction: {item.get('correction_en', '')}  ·  Source reference: {src_t_en}")
    else:
        info_bi(
            "큰 문제는 감지되지 않았습니다. 촬영 각도와 추적 품질을 확인하면서 반복 테스트하세요.",
            "No major issue was detected. Check the camera angle and tracking quality, then test again.",
        )

    h3("타임라인 피드백", "Timeline feedback")
    rows = []
    for item in report.get("feedback", []):
        rows.append({
            "리뷰 시간": format_time(item.get("review_time_sec", item.get("time_sec", 0.0))),
            "Review time": format_time_en(item.get("review_time_sec", item.get("time_sec", 0.0))),
            "원본 참고": format_time(item.get("source_time_sec", 0.0)) if item.get("source_time_sec") is not None else "-",
            "Source ref": format_time_en(item.get("source_time_sec", 0.0)) if item.get("source_time_sec") is not None else "-",
            "동작": item.get("skill", ""),
            "Skill": item.get("skill_en", ""),
            "구간": item.get("phase", ""),
            "Phase": item.get("phase_en", ""),
            "심각도": item.get("severity", ""),
            "Severity": item.get("severity_en", ""),
            "문제": item.get("title", ""),
            "Issue": item.get("title_en", ""),
            "교정": item.get("correction", ""),
            "Correction": item.get("correction_en", ""),
        })
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        info_bi(
            "피드백 항목이 없습니다. 선수가 더 크게 보이게 크롭하거나 분석 동작을 바꿔보세요.",
            "No feedback items were found. Try cropping so the player is larger, or choose a different skill to analyze.",
        )

    report_json = json.dumps(report, ensure_ascii=False, indent=2)
    st.download_button(
        inline_label("JSON 리포트 다운로드", "Download JSON report"),
        data=report_json.encode("utf-8"),
        file_name="volleycoach_report.json",
        mime="application/json",
    )
