from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, List, Optional


@dataclass
class FeedbackItem:
    time_sec: float
    skill: str
    phase: str
    issue_code: str
    severity: str
    title: str
    message: str
    correction: str
    metrics: Dict[str, float]

    def to_dict(self) -> Dict:
        return asdict(self)


def severity_score(severity: str) -> int:
    return {"low": 1, "medium": 2, "high": 3}.get(severity, 1)


def score_from_feedback(items: List[FeedbackItem]) -> int:
    if not items:
        return 90
    penalty = sum({"low": 4, "medium": 8, "high": 13}.get(i.severity, 5) for i in items)
    return max(35, min(95, 92 - penalty))


def top_priorities(items: List[FeedbackItem], max_items: int = 3) -> List[FeedbackItem]:
    return sorted(items, key=lambda x: (-severity_score(x.severity), x.time_sec))[:max_items]


def quality_label(rate: float, visibility: Optional[float] = None) -> str:
    if rate >= 0.75 and (visibility is None or visibility >= 0.65):
        return "좋음"
    if rate >= 0.45:
        return "보통"
    return "낮음"


def quality_reason(rate: float, visibility: Optional[float] = None) -> List[str]:
    reasons: List[str] = []
    if rate < 0.45:
        reasons.append("포즈가 안정적으로 잡힌 프레임이 적습니다. 선수가 작거나 가려졌을 수 있습니다.")
    elif rate < 0.75:
        reasons.append("일부 구간에서 포즈 추적이 끊겼습니다. 피드백을 보수적으로 해석하세요.")
    if visibility is not None and visibility < 0.55:
        reasons.append("관절 visibility가 낮습니다. 조명, 빠른 움직임, 겹침이 영향을 줄 수 있습니다.")
    if not reasons:
        reasons.append("전신 포즈가 비교적 안정적으로 추적되었습니다.")
    return reasons
