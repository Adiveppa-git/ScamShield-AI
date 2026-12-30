"""Evidence-grounded confidence and uncertainty assessor (M6).

Classifies retrieval & evidence coverage into five qualitative levels:
    - `strong`
    - `partial`
    - `insufficient`
    - `conflicting`
    - `unverified_project`

Important invariant:
    These assessments reflect retrieval quality and evidence coverage ONLY —
    they are NOT scientifically calibrated probabilities of correctness.

Zero circular imports (never imports `assistant_service.py`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

ConfidenceBand = Literal[
    "strong",
    "partial",
    "insufficient",
    "conflicting",
    "unverified_project",
]

_CONFLICT_POS_RE = re.compile(r"(?i)\b(?:verified_implemented|is\s+implemented|supported|available)\b")
_CONFLICT_NEG_RE = re.compile(r"(?i)\b(?:not\s+(?:currently\s+)?implemented|planned_or_not_implemented|not\s+supported|unavailable)\b")


@dataclass(frozen=True)
class ConfidenceAssessment:
    """Qualitative evidence-coverage assessment (never a calibrated probability)."""

    level: ConfidenceBand
    coverage_score: float  # Heuristic retrieval-coverage index in [0.0, 1.0] (NOT calibrated prob)
    explanation: str
    should_use_llm: bool
    recommended_fallback_reason: str | None = None
    clarification_prompt: str | None = None
    notes: list[str] = field(default_factory=list)


class ConfidenceAssessor:
    """Evaluates assembled evidence quality prior to LLM synthesis."""

    def assess(
        self,
        *,
        assembled: Any,
        question_mode: str = "educational",
        pending_clarification: str | None = None,
    ) -> ConfidenceAssessment:
        """Return an honest qualitative assessment of evidence strength & conflicts."""
        items = list(getattr(assembled, "items", None) or [])
        sufficient = bool(getattr(assembled, "sufficient_evidence", False))
        has_unverified_project = bool(getattr(assembled, "has_unverified_project_evidence", False))
        project_count = int(getattr(assembled, "project_evidence_count", 0))

        # 1. Insufficient evidence or unresolved platform clarification
        if not sufficient or not items:
            return ConfidenceAssessment(
                level="insufficient",
                coverage_score=0.0,
                explanation=(
                    "No sufficiently relevant verified evidence was retrieved. "
                    "Internal coverage scores reflect retrieval match strength, not calibrated probability."
                ),
                should_use_llm=False,
                recommended_fallback_reason="insufficient_evidence",
                clarification_prompt=(
                    "Could you clarify which specific platform, scam type, or ScamShield AI "
                    "feature you are asking about?"
                ),
            )

        # 2. Check for conflicting project/cyber statements (e.g., implemented vs not implemented)
        project_items = [it for it in items if getattr(it, "kind", None) == "project_knowledge"]
        if len(project_items) >= 2:
            statuses = set()
            for it in project_items:
                for u in getattr(it, "uncertainties", []) or []:
                    if "verified_implemented" in u:
                        statuses.add("implemented")
                    elif "planned_or_not_implemented" in u:
                        statuses.add("not_implemented")
            if "implemented" in statuses and "not_implemented" in statuses:
                return ConfidenceAssessment(
                    level="conflicting",
                    coverage_score=0.35,
                    explanation=(
                        "Retrieved project entries contain both implemented and not-implemented "
                        "statuses for closely matched topics. Showing cautious grounded guidance."
                    ),
                    should_use_llm=False,
                    recommended_fallback_reason="conflicting_evidence",
                    clarification_prompt=(
                        "Which specific ScamShield AI feature would you like me to verify?"
                    ),
                    notes=["Detected mixed verified_implemented and planned_or_not_implemented statuses."],
                )

        # Also check opposing explicit factual assertions inside non-project facts
        if len(items) >= 2:
            pos_hits = any(
                _CONFLICT_POS_RE.search(" ".join(getattr(it, "facts", []) or []))
                for it in items
            )
            neg_hits = any(
                _CONFLICT_NEG_RE.search(" ".join(getattr(it, "facts", []) or []))
                for it in items
            )
            if pos_hits and neg_hits and project_count == 0 and any(
                "contradict" in " ".join(getattr(it, "uncertainties", []) or []).lower()
                for it in items
            ):
                return ConfidenceAssessment(
                    level="conflicting",
                    coverage_score=0.35,
                    explanation="Retrieved evidence contains conflicting signals; using cautious fallback.",
                    should_use_llm=False,
                    recommended_fallback_reason="conflicting_evidence",
                )

        # 3. Unverified / planned-only project information
        if has_unverified_project and project_count > 0:
            non_unverified = [
                it
                for it in project_items
                if not any(
                    marker in " ".join(getattr(it, "uncertainties", []) or [])
                    for marker in ("unverified", "planned_or_not_implemented")
                )
            ]
            if not non_unverified:
                top_score = max(
                    (float(it.relevance_score or 0.0) for it in project_items),
                    default=0.3,
                )
                return ConfidenceAssessment(
                    level="unverified_project",
                    coverage_score=round(min(top_score, 0.5), 3),
                    explanation=(
                        "Retrieved project entry is explicitly marked unverified or not implemented. "
                        "Response must not present it as live or implemented."
                    ),
                    should_use_llm=True,
                    notes=["Unverified or planned_or_not_implemented project evidence only."],
                )

        # 4. Pending clarification (e.g., alternative platforms)
        if pending_clarification:
            return ConfidenceAssessment(
                level="partial",
                coverage_score=0.45,
                explanation="Evidence is partial pending user clarification.",
                should_use_llm=False,
                recommended_fallback_reason="pending_clarification",
                clarification_prompt="Which specific account or platform is affected?",
            )

        # 5. Strong vs partial based on best retrieval relevance & confidence labels
        scores = [
            float(it.relevance_score)
            for it in items
            if getattr(it, "relevance_score", None) is not None
        ]
        top_score = max(scores) if scores else 0.5
        confs = {str(getattr(it, "confidence", "")).lower() for it in items}
        notes = [
            "Qualitative coverage reflects retrieval match quality, not calibrated probability."
        ]

        if "high" in confs and top_score >= 0.45:
            return ConfidenceAssessment(
                level="strong",
                coverage_score=round(min(top_score, 1.0), 3),
                explanation="Strong retrieved evidence coverage supports grounded response generation.",
                should_use_llm=True,
                notes=notes,
            )

        return ConfidenceAssessment(
            level="partial",
            coverage_score=round(min(max(top_score, 0.25), 0.75), 3),
            explanation=(
                "Partial evidence coverage — response should stay concise and clearly "
                "acknowledge limitations where details are not directly verified."
            ),
            should_use_llm=True,
            notes=notes + ([f"question_mode={question_mode}"] if question_mode else []),
        )
