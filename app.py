from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

import cv2
import pandas as pd
import streamlit as st

from src.pipeline import analyze_video_file
from src.pose_backend import extract_first_frame
from src.ui_helpers import cleanup_old_temp_files, format_time, save_uploaded_file

st.set_page_config(page_title="VolleyCoach MVP", page_icon="🏐", layout="wide")

st.markdown("""
<style>
.main .block-container { padding-top: 1.2rem; }
.metric-card { border: 1px solid #e6e6e6; padding: 1rem; border-radius: 12px; background: #fafafa; }
.small-muted { color: #666; font-size: 0.92rem; }
.issue-high { color: #b00020; font-weight: 700; }
.issue-medium { color: #b35c00; font-weight: 700; }
.issue-low { color: #555; font-weight: 700; }
</style>
""", unsafe_allow_html=True)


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
st.caption("배구 클럽 회원 영상 업로드 → 포즈 추적 → 분석 리뷰 영상 → 리뷰 타임라인 피드백/JSON 리포트 생성")

if ACCESS_CODE:
    if "access_ok" not in st.session_state:
        st.session_state["access_ok"] = False

    if not st.session_state["access_ok"]:
        st.subheader("접근 코드")
        code = st.text_input("클럽/테스트용 접근 코드를 입력하세요", type="password")
        if st.button("입장", type="primary"):
            if code == ACCESS_CODE:
                st.session_state["access_ok"] = True
                st.rerun()
            else:
                st.error("접근 코드가 맞지 않습니다.")
        st.stop()

with st.expander("이용 전 안내", expanded=True):
    st.markdown(
        f"""
- 이 앱은 **배구 자세 참고용 분석 도구**입니다. 전문 코치의 판단을 대체하지 않습니다.
- 다른 사람이 나온 영상을 업로드할 경우, 반드시 해당 사람의 동의를 받은 영상만 사용하세요.
- 영상과 분석 결과는 서버에 장기 보관하지 않도록 설계되어 있으며, 오래된 임시 파일은 자동 정리됩니다.
- 무료 공개 모드에서는 서버 보호를 위해 업로드는 최대 **{MAX_UPLOAD_MB}MB**, 분석 길이는 최대 **{MAX_ANALYSIS_SECONDS if MAX_ANALYSIS_SECONDS > 0 else '무제한'}초**로 제한됩니다.
"""
    )

with st.sidebar:
    st.header("분석 설정")
    skill = st.selectbox(
        "분석 동작",
        options=["serve", "receive", "spike", "movement", "combined"],
        format_func=lambda x: {
            "serve": "서브",
            "receive": "리시브/디그 준비 자세",
            "spike": "스파이크/점프/착지",
            "movement": "이동/복귀",
            "combined": "자동 요약",
        }[x],
        index=0,
    )
    handedness = st.radio("주 사용 손", ["right", "left"], format_func=lambda x: "오른손" if x == "right" else "왼손", horizontal=True)

    fps_max = 6 if PUBLIC_MODE else 12
    fps_default = 4 if PUBLIC_MODE else 6
    sample_fps = st.slider("분석 FPS", min_value=3, max_value=fps_max, value=fps_default, help="무료 공개 모드에서는 서버 보호를 위해 3~6fps를 권장합니다.")
    min_conf = st.slider("포즈 감지 신뢰도", min_value=0.30, max_value=0.80, value=0.50, step=0.05)

    if MAX_ANALYSIS_SECONDS > 0:
        max_seconds = st.number_input(
            "최대 분석 길이(초)",
            min_value=5,
            max_value=MAX_ANALYSIS_SECONDS,
            value=min(60, MAX_ANALYSIS_SECONDS),
            help="무료 공개 모드에서는 긴 영상도 이 길이까지만 분석합니다.",
        )
    else:
        max_seconds = st.number_input("최대 분석 길이(초, 0이면 전체)", min_value=0, max_value=600, value=0)

    st.divider()
    st.markdown("**선수 선택용 크롭**")
    st.caption("여러 명이 나오면 분석할 선수가 들어오도록 화면을 좁히세요.")
    crop_left = st.slider("왼쪽 자르기 %", 0, 80, 0)
    crop_right = st.slider("오른쪽 끝 %", 20, 100, 100)
    crop_top = st.slider("위쪽 자르기 %", 0, 80, 0)
    crop_bottom = st.slider("아래쪽 끝 %", 20, 100, 100)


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
    f"회원 영상을 업로드하세요. 최대 {MAX_UPLOAD_MB}MB",
    type=["mp4", "mov", "m4v", "avi"],
    accept_multiple_files=False,
)

if uploaded is None:
    st.info("왼쪽 설정은 기본값으로 두고, 먼저 서브 영상 하나를 업로드해서 테스트하면 됩니다.")
    st.markdown("""
### 첫 버전에서 가능한 분석
- **서브**: 준비 자세, 임팩트 팔꿈치, 임팩트 높이, 몸 기울기, 팔로우스루
- **리시브/디그**: 자세 높이, 발 간격, 플랫폼 준비, 중심 기울기
- **스파이크**: 점프 전 로딩, 팔 스윙, 착지 무릎 정렬
- **이동/복귀**: 전체 이동 방향성, 복귀 부족 힌트

정확도는 촬영 각도에 영향을 받습니다. 전신이 보이고 한 명이 크게 잡힌 영상일수록 좋습니다.
""")
    st.stop()

if uploaded.size > MAX_UPLOAD_MB * 1024 * 1024:
    st.error(f"업로드 파일이 너무 큽니다. 현재 파일: {uploaded.size / 1024 / 1024:.1f}MB / 제한: {MAX_UPLOAD_MB}MB")
    st.stop()

suffix = Path(uploaded.name).suffix or ".mp4"
video_path = save_uploaded_file(uploaded, suffix=suffix)

source_duration = _video_duration_sec(video_path)
if source_duration is not None:
    st.caption(f"업로드 영상 길이: {format_time(source_duration)}")
    if MAX_ANALYSIS_SECONDS > 0 and source_duration > float(max_seconds):
        st.warning(f"무료 공개 모드에서는 앞부분 {format_time(float(max_seconds))}까지만 분석합니다. 원본 전체 영상은 업로드되어도 전체 분석하지 않습니다.")

crop_rect = (crop_left / 100.0, crop_top / 100.0, crop_right / 100.0, crop_bottom / 100.0)
if crop_rect == (0.0, 0.0, 1.0, 1.0):
    crop_rect = None

col1, col2 = st.columns([1, 1])
with col1:
    st.subheader("원본 영상")
    st.video(video_path)
with col2:
    st.subheader("분석 영역 미리보기")
    try:
        frame = extract_first_frame(video_path, crop_rect=crop_rect)
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        st.image(frame_rgb, use_container_width=True)
    except Exception as exc:
        st.warning(f"첫 프레임을 읽지 못했습니다: {exc}")

if st.button("분석 시작", type="primary", use_container_width=True):
    out_dir = tempfile.mkdtemp(prefix="volleycoach_")
    with st.spinner("포즈를 추적하고 피드백을 생성하는 중입니다..."):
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
            st.error("분석 중 오류가 발생했습니다.")
            st.exception(exc)
            st.stop()

    st.success("분석 완료")
    st.session_state["last_report"] = report

if "last_report" in st.session_state:
    report = st.session_state["last_report"]
    st.divider()
    st.subheader("분석 결과")

    meta = report.get("video_meta", {})
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("점수", f"{report['summary']['score']} / 100")
    m2.metric("문제 수", report['summary']['issue_count'])
    m3.metric("분석 정확도", report['quality']['label'])
    m4.metric("포즈 감지율", f"{report['quality']['pose_detection_rate']*100:.1f}%")
    m5.metric("리뷰 영상 길이", format_time(meta.get("review_duration_sec", 0.0)))

    st.caption("피드백 시간은 원본 영상 시간이 아니라 **분석 리뷰 영상의 재생 시간** 기준입니다. 원본 시간은 참고용으로만 같이 저장됩니다.")

    for reason in report["quality"].get("reasons", []):
        st.caption(f"- {reason}")

    artifacts = report.get("artifacts", {})
    annotated = artifacts.get("annotated_video")
    if annotated and Path(annotated).exists():
        st.subheader("분석 리뷰 영상")
        st.caption("원본 전체 영상이 아니라, 포즈가 감지된 샘플 프레임만 모은 리뷰 영상입니다. 아래 타임라인 피드백은 이 리뷰 영상 시간과 맞습니다.")
        st.video(annotated)
        st.download_button(
            "분석 리뷰 영상 다운로드",
            data=Path(annotated).read_bytes(),
            file_name="volleycoach_review.mp4",
            mime="video/mp4",
        )

    st.subheader("가장 먼저 고칠 점")
    priorities = report["summary"].get("top_priorities", [])
    if priorities:
        for i, item in enumerate(priorities, start=1):
            review_t = format_time(item.get("review_time_sec", item.get("time_sec", 0.0)))
            src_t = format_time(item.get("source_time_sec", 0.0)) if item.get("source_time_sec") is not None else "-"
            st.markdown(f"**{i}. 리뷰 {review_t} — {item['title']}**")
            st.write(item["message"])
            st.caption(f"교정: {item['correction']}  ·  원본 참고: {src_t}")
    else:
        st.write("큰 문제는 감지되지 않았습니다. 촬영 각도와 추적 품질을 확인하면서 반복 테스트하세요.")

    st.subheader("타임라인 피드백")
    rows = []
    for item in report.get("feedback", []):
        rows.append({
            "리뷰 시간": format_time(item.get("review_time_sec", item.get("time_sec", 0.0))),
            "원본 참고": format_time(item.get("source_time_sec", 0.0)) if item.get("source_time_sec") is not None else "-",
            "동작": item.get("skill", ""),
            "구간": item.get("phase", ""),
            "심각도": item.get("severity", ""),
            "문제": item.get("title", ""),
            "교정": item.get("correction", ""),
        })
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info("피드백 항목이 없습니다. 선수가 더 크게 보이게 크롭하거나 분석 동작을 바꿔보세요.")

    report_json = json.dumps(report, ensure_ascii=False, indent=2)
    st.download_button(
        "JSON 리포트 다운로드",
        data=report_json.encode("utf-8"),
        file_name="volleycoach_report.json",
        mime="application/json",
    )
