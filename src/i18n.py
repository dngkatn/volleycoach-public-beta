from __future__ import annotations

from typing import Dict, Iterable, List, Tuple


def inline_label(ko: str, en: str) -> str:
    """Compact bilingual label for Streamlit widgets."""
    return f"{ko} / {en}"


def block_html(ko: str, en: str, tag: str = "div") -> str:
    """Two-line bilingual HTML block: Korean first, English below."""
    return f"<{tag}>{ko}<br><span class='en-line'>{en}</span></{tag}>"


SKILL_LABELS: Dict[str, Tuple[str, str]] = {
    "serve": ("서브", "Serve"),
    "receive": ("리시브/디그 준비 자세", "Receive/Dig ready stance"),
    "spike": ("스파이크/점프/착지", "Spike/Jump/Landing"),
    "movement": ("이동/복귀", "Movement/Recovery"),
    "combined": ("자동 요약", "Auto summary"),
}

PHASE_LABELS: Dict[str, Tuple[str, str]] = {
    "ready": ("준비", "Ready"),
    "contact": ("임팩트", "Contact"),
    "follow_through": ("팔로우스루", "Follow-through"),
    "platform": ("플랫폼", "Platform"),
    "approach": ("어프로치", "Approach"),
    "swing": ("스윙", "Swing"),
    "landing": ("착지", "Landing"),
    "recovery": ("복귀", "Recovery"),
}

SEVERITY_LABELS: Dict[str, Tuple[str, str]] = {
    "high": ("높음", "High"),
    "medium": ("보통", "Medium"),
    "low": ("낮음", "Low"),
}

QUALITY_LABEL_EN: Dict[str, str] = {
    "좋음": "Good",
    "보통": "Fair",
    "낮음": "Low",
}

QUALITY_REASON_EN: Dict[str, str] = {
    "포즈가 안정적으로 잡힌 프레임이 적습니다. 선수가 작거나 가려졌을 수 있습니다.":
        "Only a small number of frames had stable pose detection. The player may be too small or partially blocked.",
    "일부 구간에서 포즈 추적이 끊겼습니다. 피드백을 보수적으로 해석하세요.":
        "Pose tracking was lost in some parts. Please interpret the feedback conservatively.",
    "관절 visibility가 낮습니다. 조명, 빠른 움직임, 겹침이 영향을 줄 수 있습니다.":
        "Joint visibility was low. Lighting, fast motion, or player overlap may have affected the result.",
    "전신 포즈가 비교적 안정적으로 추적되었습니다.":
        "The full-body pose was tracked relatively reliably.",
}

FEEDBACK_EN: Dict[str, Dict[str, str]] = {
    "ready_stance_too_upright": {
        "title": "Ready stance is too upright",
        "message": "During serve preparation, the knees are almost straight. This can make the serve rely too much on arm strength and reduce weight transfer.",
        "correction": "Before the toss, bend the knees slightly and prepare to shift weight from the back foot to the front foot.",
    },
    "elbow_not_extended": {
        "title": "Elbow is not fully extended at contact",
        "message": "The ball appears to be contacted before the elbow fully extends. This can reduce power transfer and directional control.",
        "correction": "Lift the elbow first, then let the hand follow through. Start with 50% power and focus only on a clean contact point.",
    },
    "contact_point_low": {
        "title": "Contact point is too low",
        "message": "The wrist is detected around or below face height. This makes it harder to contact the ball from above and may increase the chance of hitting the net.",
        "correction": "Toss the ball a little higher and slightly in front, then contact it above head height.",
    },
    "body_tilt_at_contact": {
        "title": "Body tilts to one side at contact",
        "message": "The upper-body center line moves far away from vertical. This often happens when the toss is inconsistent or the body chases the ball.",
        "correction": "At contact, keep your chest and belly button facing the target. Keep the toss consistent so your body does not have to chase it.",
    },
    "followthrough_stays_high": {
        "title": "Follow-through may be too short",
        "message": "After contact, the hand stays high instead of naturally continuing down. The swing may be stopping halfway.",
        "correction": "After contact, let the hand pass through the target line and come down naturally. Focus on finishing the swing, not just hitting hard.",
    },
    "receive_stance_high": {
        "title": "Receive ready stance is too high",
        "message": "The knees are too straight, which can make it difficult to react to low or fast balls.",
        "correction": "Just before the opponent contacts the ball, lower the knees and keep your weight slightly toward the balls of your feet.",
    },
    "feet_too_narrow": {
        "title": "Feet are too narrow",
        "message": "The feet are close to shoulder width or narrower. This can slow down the first step to either side.",
        "correction": "Place the feet slightly wider than the shoulders so the first step can start immediately.",
    },
    "platform_not_ready": {
        "title": "Platform is late or too wide",
        "message": "The wrists are far apart, so the passing platform does not look ready yet.",
        "correction": "Move while reading the ball and prepare the platform during the movement, not only at the last moment.",
    },
    "upper_body_side_tilt": {
        "title": "Upper body is leaning to one side",
        "message": "In the receive ready position, the body center is shifted to one side. This can slow down the next change of direction.",
        "correction": "Share your weight between both feet and keep the body center in the middle before receiving.",
    },
    "no_prejump_loading": {
        "title": "Not enough loading before jump",
        "message": "In the final step, the knees stay almost straight, making it harder to create upward power.",
        "correction": "Make the last two steps slightly longer, bend the knees a little, then rise with a clear down-up rhythm.",
    },
    "spike_arm_not_extended": {
        "title": "Attack swing arm is not extended enough",
        "message": "Near the contact point, the elbow is still bent, which can reduce contact height and power transfer.",
        "correction": "Lead with the elbow upward first, then let the hand come through last.",
    },
    "no_recovery_after_action": {
        "title": "Recovery movement after the action is limited",
        "message": "The movement path mostly continues in one direction. There may not be enough return movement after playing the ball.",
        "correction": "After playing the ball, immediately check the habit of returning to the next defensive or cover position.",
    },
}


def skill_label(skill: str) -> str:
    ko, en = SKILL_LABELS.get(skill, (skill, skill.title()))
    return inline_label(ko, en)


def skill_en(skill: str) -> str:
    return SKILL_LABELS.get(skill, (skill, skill.title()))[1]


def phase_en(phase: str) -> str:
    return PHASE_LABELS.get(phase, (phase, phase.replace("_", " ").title()))[1]


def severity_en(severity: str) -> str:
    return SEVERITY_LABELS.get(severity, (severity, severity.title()))[1]


def quality_label_en(label: str) -> str:
    return QUALITY_LABEL_EN.get(label, label)


def quality_reasons_en(reasons: Iterable[str]) -> List[str]:
    return [QUALITY_REASON_EN.get(reason, "Please review the video quality and pose detection results.") for reason in reasons]


def feedback_en(issue_code: str) -> Dict[str, str]:
    if issue_code.endswith("_knee_alignment"):
        return {
            "title": "Knee alignment is unstable on landing",
            "message": "During landing, one knee moves far away from the hip-ankle line. Repeating this pattern may increase knee or ankle load.",
            "correction": "Land on both feet and keep the knees pointing in the same direction as the toes.",
        }
    return FEEDBACK_EN.get(issue_code, {
        "title": "Movement pattern needs review",
        "message": "This part was flagged by the posture analysis rules and should be reviewed with the video.",
        "correction": "Compare this moment with a coach or reference video and repeat the movement slowly.",
    })


def enrich_feedback_dict(item: Dict) -> Dict:
    """Add English fields while preserving existing Korean fields."""
    issue_code = str(item.get("issue_code", ""))
    en = feedback_en(issue_code)
    item = dict(item)
    item["title_en"] = en["title"]
    item["message_en"] = en["message"]
    item["correction_en"] = en["correction"]
    item["skill_en"] = skill_en(str(item.get("skill", "")))
    item["phase_en"] = phase_en(str(item.get("phase", "")))
    item["severity_en"] = severity_en(str(item.get("severity", "")))
    return item
