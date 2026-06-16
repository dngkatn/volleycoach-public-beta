---
title: VolleyCoach
emoji: 🏐
colorFrom: blue
colorTo: green
sdk: docker
app_port: 8501
pinned: false
---

# VolleyCoach MVP

배구 클럽 회원이 핸드폰으로 찍은 영상을 업로드하면, 포즈를 추적해서 **분석 리뷰 영상**, **리뷰 타임라인 피드백**, **JSON 리포트**를 만드는 첫 배포 버전입니다.  
This is the first deployable version that lets volleyball club members upload phone-recorded videos, then generates a **pose-tracked review video**, **review-timeline feedback**, and a **JSON report**.

이 버전은 완전한 전술/포지션 AI가 아니라, 실제 클럽 영상으로 빠르게 테스트하기 위한 **자세 분석 MVP**입니다.  
This is not a full tactical/position AI yet. It is a **posture-analysis MVP** for quick testing with real club videos.

## 무료 공개 배포용 반영 사항  
## Public/free deployment features

- Hugging Face Spaces Docker 배포용 README metadata 포함  
  Includes README metadata for Hugging Face Spaces Docker deployment
- Dockerfile은 `0.0.0.0:8501`로 Streamlit 실행  
  Dockerfile runs Streamlit on `0.0.0.0:8501`
- `.streamlit/config.toml` 기본 업로드 제한 `200MB`  
  Default upload limit is `200MB`
- 앱 내부에서도 업로드 크기 제한 검사  
  The app also checks upload size internally
- 무료 공개 모드 기본 분석 길이 제한: `60초`  
  Default public/free analysis limit: `60 seconds`
- 무료 공개 모드 분석 FPS 기본값: `4fps`, 최대 `6fps`  
  Default public/free analysis FPS: `4fps`, max `6fps`
- 선택적 접근 코드 지원: `VOLLEYCOACH_ACCESS_CODE`  
  Optional access-code support via `VOLLEYCOACH_ACCESS_CODE`
- 개인정보/동의/코치 대체 불가 안내 문구 표시  
  Displays privacy/consent/training-reference notices
- 오래된 임시 업로드/분석 파일 자동 정리  
  Automatically cleans old temporary uploads and analysis outputs
- 원본 영상 전체가 아닌 **샘플링된 리뷰 영상** 기준으로 피드백 시간 표시  
  Feedback times are aligned to the **sampled review video**, not the full source video
- 한국어 문구 아래에 영어 문구를 함께 표시  
  English text is shown under Korean text throughout the UI

## 환경 변수  
## Environment variables

필요하면 Hugging Face Spaces의 Settings → Variables and secrets에서 아래 값을 설정합니다.  
Set these in Hugging Face Spaces → Settings → Variables and secrets if needed.

```bash
# 설정하면 접근 코드가 맞아야 앱을 사용할 수 있음. 비워두면 공개 접속.
# If set, users must enter this access code. If empty, the app is public.
VOLLEYCOACH_ACCESS_CODE=your-access-code

# 무료 서버 보호용 제한. 0이면 길이 제한 없음.
# Limits for protecting free servers. 0 means no analysis-length limit.
VOLLEYCOACH_MAX_ANALYSIS_SECONDS=60
VOLLEYCOACH_MAX_UPLOAD_MB=200
VOLLEYCOACH_CLEANUP_HOURS=6

# 1이면 무료 공개 모드: 분석 FPS를 3~6으로 제한.
# If 1, public/free mode limits analysis FPS to 3–6.
VOLLEYCOACH_PUBLIC_MODE=1
```

## 기능  
## Features

- 영상 업로드  
  Video upload
- 분석할 동작 선택  
  Select skill to analyze
  - 서브 / Serve
  - 리시브/디그 준비 자세 / Receive/Dig ready stance
  - 스파이크/점프/착지 / Spike/Jump/Landing
  - 이동/복귀 / Movement/Recovery
  - 자동 요약 / Auto summary
- 여러 명이 나오는 영상용 크롭 설정  
  Crop setting for videos with multiple players
- MediaPipe 기반 단일 선수 포즈 추적  
  MediaPipe-based single-player pose tracking
- 문제 장면 타임라인 생성  
  Timeline feedback for detected issues
- 분석 리뷰 MP4 생성  
  Review MP4 generation
- JSON 리포트 다운로드  
  JSON report download

## 빠른 실행  
## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install --no-compile -r requirements.txt
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

브라우저에서 `http://localhost:8501`로 접속합니다.  
Open `http://localhost:8501` in your browser.

같은 Wi-Fi의 휴대폰에서 접속하려면 Mac의 내부 IP를 확인합니다.  
To access from a phone on the same Wi-Fi, check your Mac's local IP.

```bash
ipconfig getifaddr en0
```

예를 들어 `192.168.1.23`이면 휴대폰에서 아래로 접속합니다.  
For example, if the IP is `192.168.1.23`, open this on your phone.

```text
http://192.168.1.23:8501
```

## Docker 배포  
## Docker deployment

```bash
docker build -t volleycoach-mvp .
docker run --rm -p 8501:8501 volleycoach-mvp
```

## Hugging Face Spaces 무료 배포  
## Hugging Face Spaces free deployment

1. Hugging Face → Spaces → Create new Space  
   Hugging Face → Spaces → Create new Space
2. SDK는 `Docker` 선택  
   Select `Docker` as the SDK
3. Visibility는 테스트 목적이면 Public 또는 Private 선택  
   Choose Public or Private depending on your testing plan
4. 이 프로젝트 전체를 Space repo에 push  
   Push this whole project to the Space repository
5. 빌드가 끝나면 Space URL을 공유  
   Share the Space URL after the build finishes

## 리뷰 시간 기준  
## Review-time timeline

이 앱의 분석 리뷰 영상은 원본 전체 영상이 아닙니다. 포즈가 감지된 샘플 프레임만 모은 요약 영상입니다.  
The analysis review video is not the full source video. It is a compact video made from sampled frames where pose was detected.

- UI의 주요 피드백 시간: `리뷰 시간`  
  Main feedback time in the UI: `Review time`
- 원본 참고 위치: `원본 참고`  
  Source reference position: `Source ref`

따라서 사용자는 **분석 리뷰 영상의 재생 시간**을 기준으로 피드백을 보면 됩니다.  
Users should read feedback based on the **analysis review video playback time**.

## 주의  
## Notes

- 이 앱은 배구 자세 참고용 분석 도구이며 전문 코치 판단을 대체하지 않습니다.  
  This app is a volleyball posture reference tool and does not replace a real coach.
- 다른 사람이 나온 영상은 동의를 받은 뒤 업로드해야 합니다.  
  Upload videos with other people only when you have their permission.
- 무료 서버에서는 긴 영상/동시 사용자 처리에 한계가 있습니다.  
  Free servers have limits for long videos and simultaneous users.
- 현재는 한 명의 자세 분석 중심이며, 팀 전술/포지션 전체 분석은 후속 기능입니다.  
  Current analysis focuses on one player's posture. Full team tactics/position analysis is a future feature.
