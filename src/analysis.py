from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .feedback import FeedbackItem, quality_label, quality_reason, score_from_feedback, top_priorities
from .i18n import enrich_feedback_dict, quality_label_en, quality_reasons_en
from .geometry import angle_degrees, distance, line_deviation, midpoint, percentile, safe_mean, vertical_tilt_degrees
from .pose_backend import PoseFrame


def _phase(frames: List[PoseFrame], start: float, end: float) -> List[PoseFrame]:
    if not frames:
        return []
    t0, t1 = frames[0].time_sec, frames[-1].time_sec
    span = max(1e-6, t1 - t0)
    return [f for f in frames if start <= (f.time_sec - t0) / span <= end]


def _first(frames: List[PoseFrame]) -> Optional[PoseFrame]:
    return frames[0] if frames else None


def _avg_knee_angle(frames: List[PoseFrame]) -> Optional[float]:
    vals = []
    for f in frames:
        l = angle_degrees(f.get("left_hip"), f.get("left_knee"), f.get("left_ankle"))
        r = angle_degrees(f.get("right_hip"), f.get("right_knee"), f.get("right_ankle"))
        vals.append(safe_mean([l, r]))
    return safe_mean(vals)


def _avg_elbow_angle(frames: List[PoseFrame], side: str) -> Optional[float]:
    vals = []
    for f in frames:
        vals.append(angle_degrees(f.get(f"{side}_shoulder"), f.get(f"{side}_elbow"), f.get(f"{side}_wrist")))
    return safe_mean(vals)


def _shoulder_width(f: PoseFrame) -> Optional[float]:
    return distance(f.get("left_shoulder"), f.get("right_shoulder"))


def _hip_center(f: PoseFrame) -> Optional[Tuple[float, float]]:
    return midpoint(f.get("left_hip"), f.get("right_hip"))


def _shoulder_center(f: PoseFrame) -> Optional[Tuple[float, float]]:
    return midpoint(f.get("left_shoulder"), f.get("right_shoulder"))


def _body_scale(f: PoseFrame) -> float:
    sw = _shoulder_width(f)
    hipw = distance(f.get("left_hip"), f.get("right_hip"))
    torso = distance(_shoulder_center(f), _hip_center(f))
    vals = [v for v in [sw, hipw, torso] if v is not None and v > 1]
    return max(1.0, safe_mean(vals) or max(f.width, f.height) * 0.08)


def _contact_proxy(frames: List[PoseFrame], side: str) -> Optional[PoseFrame]:
    if not frames:
        return None
    # Serve/spike contact proxy: after the early preparation part, dominant wrist highest in the image.
    candidate = _phase(frames, 0.25, 0.78) or frames
    scored = []
    for f in candidate:
        w = f.get(f"{side}_wrist")
        e = f.get(f"{side}_elbow")
        if not w or w.get("visibility", 0.0) < 0.35:
            continue
        elbow = angle_degrees(f.get(f"{side}_shoulder"), e, w)
        score = w["y"] - 0.15 * (elbow or 0)  # high wrist + extended elbow wins
        scored.append((score, f))
    return min(scored, key=lambda x: x[0])[1] if scored else None


def _add(items: List[FeedbackItem], **kwargs):
    items.append(FeedbackItem(**kwargs))


def analyze_serve(frames: List[PoseFrame], handedness: str = "right") -> List[FeedbackItem]:
    items: List[FeedbackItem] = []
    if len(frames) < 3:
        return items
    side = handedness
    ready = _phase(frames, 0.00, 0.22)
    follow = _phase(frames, 0.72, 1.00)
    contact = _contact_proxy(frames, side)
    first = _first(frames)

    ready_knee = _avg_knee_angle(ready)
    if ready_knee and ready_knee > 165:
        _add(items,
             time_sec=ready[len(ready)//2].time_sec if ready else frames[0].time_sec,
             skill="serve", phase="ready", issue_code="ready_stance_too_upright", severity="medium",
             title="준비 자세가 높습니다",
             message="서브 준비 때 무릎이 거의 펴져 있습니다. 팔 힘만 쓰게 되고 체중 이동이 작아질 수 있습니다.",
             correction="토스 전에 무릎을 아주 살짝 접고, 뒷발에서 앞발로 체중이 넘어갈 준비를 만드세요.",
             metrics={"avg_knee_angle_deg": round(ready_knee, 1)})

    if contact:
        elbow = angle_degrees(contact.get(f"{side}_shoulder"), contact.get(f"{side}_elbow"), contact.get(f"{side}_wrist"))
        wrist = contact.get(f"{side}_wrist")
        nose = contact.get("nose")
        shoulder_c = _shoulder_center(contact)
        hip_c = _hip_center(contact)
        tilt = vertical_tilt_degrees(shoulder_c, hip_c)
        scale = _body_scale(contact)
        if elbow and elbow < 155:
            _add(items,
                 time_sec=contact.time_sec,
                 skill="serve", phase="contact", issue_code="elbow_not_extended", severity="high" if elbow < 140 else "medium",
                 title="임팩트 때 팔꿈치가 덜 펴집니다",
                 message="공을 치는 순간 팔꿈치가 충분히 펴지기 전에 맞는 패턴입니다. 힘 전달과 방향성이 약해질 수 있습니다.",
                 correction="팔꿈치를 먼저 높게 들어 올리고, 손이 뒤따라 나오는 순서로 스윙하세요. 처음엔 50% 힘으로 타점만 맞추는 연습이 좋습니다.",
                 metrics={"elbow_angle_deg": round(elbow, 1)})
        if wrist and nose and wrist["y"] > nose["y"] + 0.08 * scale:
            _add(items,
                 time_sec=contact.time_sec,
                 skill="serve", phase="contact", issue_code="contact_point_low", severity="high",
                 title="임팩트 위치가 낮습니다",
                 message="손목 위치가 얼굴 높이보다 낮은 쪽에서 잡힙니다. 공을 위에서 누르기 어렵고 네트에 걸릴 가능성이 커집니다.",
                 correction="토스를 조금 더 앞쪽과 위쪽으로 올리고, 머리보다 높은 위치에서 공을 맞추는 느낌으로 연습하세요.",
                 metrics={"wrist_y": round(wrist["y"], 1), "nose_y": round(nose["y"], 1)})
        if tilt and tilt > 22:
            _add(items,
                 time_sec=contact.time_sec,
                 skill="serve", phase="contact", issue_code="body_tilt_at_contact", severity="medium",
                 title="임팩트 순간 몸이 한쪽으로 기울어집니다",
                 message="상체 중심선이 세로축에서 많이 벗어납니다. 토스가 흔들리거나 몸을 따라가며 치는 경우에 자주 나옵니다.",
                 correction="공을 치는 순간 가슴과 배꼽이 목표 방향을 향하도록 유지하고, 토스를 몸이 따라가지 않게 일정하게 올리세요.",
                 metrics={"body_tilt_deg": round(tilt, 1)})

    if first and follow:
        fw = [f.get(f"{side}_wrist") for f in follow]
        shoulder_y = [(_shoulder_center(f) or (0, 0))[1] for f in follow if _shoulder_center(f)]
        wrist_y_mean = safe_mean([p["y"] for p in fw if p])
        shoulder_y_mean = safe_mean(shoulder_y)
        if wrist_y_mean is not None and shoulder_y_mean is not None and wrist_y_mean < shoulder_y_mean:
            _add(items,
                 time_sec=follow[0].time_sec,
                 skill="serve", phase="follow_through", issue_code="followthrough_stays_high", severity="low",
                 title="팔로우스루가 짧을 수 있습니다",
                 message="공을 친 뒤 손이 충분히 내려오지 않고 높은 위치에 남아 있습니다. 스윙이 중간에서 끊길 수 있습니다.",
                 correction="임팩트 후 손이 목표 방향을 지나 자연스럽게 내려오게 하세요. 힘을 주기보다 끝까지 휘두르는 느낌이 중요합니다.",
                 metrics={"follow_wrist_y": round(wrist_y_mean, 1), "shoulder_y": round(shoulder_y_mean, 1)})
    return items


def analyze_receive(frames: List[PoseFrame], handedness: str = "right") -> List[FeedbackItem]:
    items: List[FeedbackItem] = []
    if len(frames) < 3:
        return items
    core = _phase(frames, 0.15, 0.85) or frames
    knee = _avg_knee_angle(core)
    mid = core[len(core)//2]
    if knee and knee > 160:
        _add(items,
             time_sec=mid.time_sec,
             skill="receive", phase="ready", issue_code="receive_stance_high", severity="high" if knee > 170 else "medium",
             title="리시브 준비 자세가 높습니다",
             message="무릎 각도가 많이 펴져 있어 낮은 공이나 빠른 공에 반응하기 어렵습니다.",
             correction="상대가 치기 직전에는 무릎을 낮추고, 발뒤꿈치보다 앞꿈치 쪽에 중심을 두세요.",
             metrics={"avg_knee_angle_deg": round(knee, 1)})

    sw = _shoulder_width(mid)
    lw, rw = mid.get("left_wrist"), mid.get("right_wrist")
    la, ra = mid.get("left_ankle"), mid.get("right_ankle")
    if sw:
        feet = distance(la, ra)
        wrists = distance(lw, rw)
        if feet and feet < sw * 1.15:
            _add(items,
                 time_sec=mid.time_sec,
                 skill="receive", phase="ready", issue_code="feet_too_narrow", severity="medium",
                 title="발 간격이 좁습니다",
                 message="발 간격이 어깨 너비와 비슷하거나 더 좁습니다. 좌우 이동 시작이 느려질 수 있습니다.",
                 correction="발을 어깨보다 조금 더 넓게 두고, 첫 스텝이 바로 나갈 수 있게 준비하세요.",
                 metrics={"feet_width_px": round(feet, 1), "shoulder_width_px": round(sw, 1)})
        if wrists and wrists > sw * 1.25:
            _add(items,
                 time_sec=mid.time_sec,
                 skill="receive", phase="platform", issue_code="platform_not_ready", severity="medium",
                 title="팔 플랫폼 준비가 늦거나 넓습니다",
                 message="손목 사이가 넓게 벌어져 있어 리시브 플랫폼이 아직 만들어지지 않은 상태로 보입니다.",
                 correction="공 방향을 확인하면서 이동하고, 맞기 직전이 아니라 이동 중에 팔 플랫폼을 미리 만들어 주세요.",
                 metrics={"wrist_distance_px": round(wrists, 1), "shoulder_width_px": round(sw, 1)})

    shoulder_c = _shoulder_center(mid)
    hip_c = _hip_center(mid)
    tilt = vertical_tilt_degrees(shoulder_c, hip_c)
    if tilt and tilt > 25:
        _add(items,
             time_sec=mid.time_sec,
             skill="receive", phase="ready", issue_code="upper_body_side_tilt", severity="low",
             title="상체가 한쪽으로 기울어져 있습니다",
             message="리시브 준비 시 몸 중심이 한쪽으로 치우쳐 있습니다. 다음 방향 전환이 느려질 수 있습니다.",
             correction="양발에 체중을 나눠 싣고, 공을 받기 전에는 몸 중심을 가운데에 두세요.",
             metrics={"body_tilt_deg": round(tilt, 1)})
    return items


def analyze_spike(frames: List[PoseFrame], handedness: str = "right") -> List[FeedbackItem]:
    items: List[FeedbackItem] = []
    if len(frames) < 4:
        return items
    # Jump/contact proxy: highest hip center in the image after approach.
    scored = []
    for f in _phase(frames, 0.35, 0.80) or frames:
        hc = _hip_center(f)
        if hc:
            scored.append((hc[1], f))
    jump = min(scored, key=lambda x: x[0])[1] if scored else frames[len(frames)//2]
    before = [f for f in frames if f.time_sec < jump.time_sec]
    pre = before[-max(1, len(before)//4):] if before else [frames[0]]
    pre_knee = _avg_knee_angle(pre)
    side = handedness
    elbow = angle_degrees(jump.get(f"{side}_shoulder"), jump.get(f"{side}_elbow"), jump.get(f"{side}_wrist"))
    if pre_knee and pre_knee > 158:
        _add(items,
             time_sec=pre[-1].time_sec,
             skill="spike", phase="approach", issue_code="no_prejump_loading", severity="medium",
             title="점프 직전 중심을 충분히 낮추지 않습니다",
             message="마지막 스텝에서 무릎이 거의 펴져 있어 위로 튀어 오르는 힘을 만들기 어렵습니다.",
             correction="마지막 두 스텝에서 보폭을 조금 넓히고, 무릎을 살짝 접었다가 위로 올라가는 리듬을 만드세요.",
             metrics={"prejump_knee_angle_deg": round(pre_knee, 1)})
    if elbow and elbow < 145:
        _add(items,
             time_sec=jump.time_sec,
             skill="spike", phase="swing", issue_code="spike_arm_not_extended", severity="medium",
             title="공격 스윙에서 팔이 덜 펴집니다",
             message="타점 근처에서 팔꿈치가 많이 굽어 있어 높은 타점과 힘 전달이 줄어들 수 있습니다.",
             correction="팔꿈치를 먼저 위로 끌어올리고, 손이 마지막에 따라 나오는 순서로 스윙하세요.",
             metrics={"elbow_angle_deg": round(elbow, 1)})

    # Very conservative landing valgus hint. Works best on front/diagonal views.
    late = _phase(frames, 0.75, 1.00) or []
    for f in late[:2]:
        for side2 in ["left", "right"]:
            hip = f.get(f"{side2}_hip")
            knee = f.get(f"{side2}_knee")
            ankle = f.get(f"{side2}_ankle")
            if hip and knee and ankle:
                dev = line_deviation((knee["x"], knee["y"]), (hip["x"], hip["y"]), (ankle["x"], ankle["y"]))
                scale = _body_scale(f)
                if dev > scale * 0.28:
                    _add(items,
                         time_sec=f.time_sec,
                         skill="spike", phase="landing", issue_code=f"{side2}_knee_alignment", severity="medium",
                         title="착지 때 무릎 정렬이 흔들립니다",
                         message=f"착지 구간에서 {side2} 무릎이 엉덩이-발목 라인에서 많이 벗어납니다. 반복되면 무릎/발목 부담이 커질 수 있습니다.",
                         correction="양발로 착지하고, 무릎이 발끝과 같은 방향을 보게 유지하세요.",
                         metrics={"knee_line_deviation_px": round(dev, 1), "body_scale_px": round(scale, 1)})
                    return items
    return items


def analyze_movement(frames: List[PoseFrame], handedness: str = "right") -> List[FeedbackItem]:
    items: List[FeedbackItem] = []
    if len(frames) < 5:
        return items
    centers = [(f.time_sec, _hip_center(f)) for f in frames]
    centers = [(t, c) for t, c in centers if c]
    if len(centers) < 5:
        return items
    # Simple mobility/recovery heuristics without court calibration.
    first_t, first_c = centers[0]
    last_t, last_c = centers[-1]
    path = 0.0
    for (_, a), (_, b) in zip(centers, centers[1:]):
        path += distance(a, b) or 0.0
    net = distance(first_c, last_c) or 0.0
    if path > 0 and net / path > 0.72:
        _add(items,
             time_sec=last_t,
             skill="movement", phase="recovery", issue_code="no_recovery_after_action", severity="low",
             title="동작 후 복귀 움직임이 적습니다",
             message="전체 이동 경로가 한 방향으로만 이어집니다. 공 처리 후 기본 위치로 돌아오는 장면이 부족할 수 있습니다.",
             correction="공을 처리한 뒤 바로 다음 수비/커버 위치로 돌아오는 습관을 체크하세요.",
             metrics={"path_px": round(path, 1), "net_displacement_px": round(net, 1)})
    return items


def normalize_meta(meta: Dict) -> Dict:
    """Make video metadata JSON-friendly without assuming every value is numeric.

    MediaPipe backends add strings such as pose_backend/pose_model. The previous
    implementation called round() for every value and crashed when strings were
    present.
    """
    safe = {}
    for key, value in meta.items():
        if isinstance(value, bool):
            safe[key] = value
        elif isinstance(value, (int, float)):
            safe[key] = round(float(value), 3)
        elif value is None:
            safe[key] = None
        else:
            safe[key] = str(value)
    return safe


def analyze_pose_frames(
    frames: List[PoseFrame],
    meta: Dict[str, float],
    skill: str,
    handedness: str = "right",
) -> Dict:
    if skill == "serve":
        items = analyze_serve(frames, handedness)
    elif skill == "receive":
        items = analyze_receive(frames, handedness)
    elif skill == "spike":
        items = analyze_spike(frames, handedness)
    elif skill == "movement":
        items = analyze_movement(frames, handedness)
    else:
        # Combined mode keeps the output concise by merging unique high-priority findings.
        items = analyze_serve(frames, handedness) + analyze_receive(frames, handedness) + analyze_spike(frames, handedness) + analyze_movement(frames, handedness)
        seen = set()
        unique = []
        for item in sorted(items, key=lambda x: (x.time_sec, x.issue_code)):
            key = item.issue_code
            if key not in seen:
                unique.append(item)
                seen.add(key)
        items = unique[:8]

    vis = safe_mean([f.visibility_mean for f in frames]) if frames else None
    qlabel = quality_label(meta.get("pose_detection_rate", 0.0), vis)
    qreasons = quality_reason(meta.get("pose_detection_rate", 0.0), vis)
    top_items = [enrich_feedback_dict(i.to_dict()) for i in top_priorities(items)]
    feedback_items = [enrich_feedback_dict(i.to_dict()) for i in sorted(items, key=lambda x: x.time_sec)]
    report = {
        "app": "VolleyCoach MVP",
        "version": "0.1.2",
        "skill": skill,
        "handedness": handedness,
        "quality": {
            "label": qlabel,
            "pose_detection_rate": round(meta.get("pose_detection_rate", 0.0), 3),
            "visibility_mean": round(vis, 3) if vis is not None else None,
            "label_en": quality_label_en(qlabel),
            "reasons": qreasons,
            "reasons_en": quality_reasons_en(qreasons),
        },
        "summary": {
            "score": score_from_feedback(items),
            "issue_count": len(items),
            "top_priorities": top_items,
        },
        "feedback": feedback_items,
        "video_meta": normalize_meta(meta),
    }
    return report
