"""Extractive, zero-hallucination context summarizer for long conversations (M5).

Produces concise, bounded summaries strictly from sanitized conversation turns
and verified memory facts — NEVER invents facts, platforms, or incidents that
were not present in the actual conversation history.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Sequence

from app.services.llm.memory_sanitizer import sanitize_memory_text

DEFAULT_MAX_SUMMARY_CHARS = 900


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


@dataclass(frozen=True)
class SummaryResult:
    """Bounded, sanitized extractive conversation summary."""

    summary: str
    truncated: bool = False
    redacted: bool = False
    dropped_duplicates: int = 0
    preserved_facts: list[str] = field(default_factory=list)


class ContextSummarizer:
    """Deterministic extractive summarizer keeping critical facts without hallucination."""

    def __init__(self, *, max_summary_chars: int = DEFAULT_MAX_SUMMARY_CHARS) -> None:
        self.max_summary_chars = max(120, int(max_summary_chars))

    def summarize(
        self,
        *,
        turns: Sequence[tuple[str, str]],
        confirmed_platforms: Sequence[str] = (),
        alternative_platforms: Sequence[str] = (),
        incident_types: Sequence[str] = (),
        topic: str | None = None,
        entities: Sequence[str] = (),
        pending_clarification: str | None = None,
        prior_summary: str = "",
        known_secrets: tuple[str, ...] = (),
    ) -> SummaryResult:
        """Build a bounded, deduplicated summary strictly from supplied facts & turns."""
        facts: list[str] = []
        seen: set[str] = set()
        any_redacted = False
        dropped_dupes = 0

        def _add(line: str) -> None:
            nonlocal any_redacted, dropped_dupes
            san = sanitize_memory_text(line, max_length=260, known_secrets=known_secrets)
            if san.injection_detected or not san.text:
                return
            if san.redacted:
                any_redacted = True
            key = _norm(san.text)
            if not key or key in seen:
                dropped_dupes += 1
                return
            seen.add(key)
            facts.append(san.text)

        # Structured confirmed facts first (highest signal-to-token ratio)
        if topic:
            _add(f"Topic: {topic}")
        if incident_types:
            pretty = ", ".join(t.replace("_", " ") for t in dict.fromkeys(incident_types))
            _add(f"Incident context: {pretty}")
        if confirmed_platforms:
            _add(f"Confirmed affected platform(s): {', '.join(dict.fromkeys(confirmed_platforms))}")
        elif alternative_platforms:
            _add(
                f"Unresolved alternatives (NOT confirmed): {', '.join(dict.fromkeys(alternative_platforms))}"
            )
        if entities:
            _add(f"Mentioned artifacts: {', '.join(dict.fromkeys(entities))}")
        if pending_clarification:
            _add(f"Pending clarification: {pending_clarification}")

        # Retain non-duplicate user points from evicted turns (never assistant boilerplate)
        for role, content in turns:
            if role != "user":
                continue
            clean = sanitize_memory_text(content, max_length=200, known_secrets=known_secrets)
            if clean.injection_detected or not clean.text:
                continue
            if clean.redacted:
                any_redacted = True
            key = _norm(clean.text)
            if not key or key in seen:
                dropped_dupes += 1
                continue
            seen.add(key)
            facts.append(f"User noted: {clean.text}")

        # Keep concise fallback carry-over from prior summary if no new user points were supplied
        if prior_summary and len(facts) < 4:
            for line in prior_summary.splitlines():
                stripped = line.strip().lstrip("- ").strip()
                if stripped.startswith("User noted:"):
                    _add(stripped)

        if not facts:
            return SummaryResult(
                summary="",
                truncated=False,
                redacted=any_redacted,
                dropped_duplicates=dropped_dupes,
                preserved_facts=[],
            )

        out_lines: list[str] = []
        used = 0
        truncated = False
        for fact in facts:
            line = f"- {fact}"
            extra = len(line) + (1 if out_lines else 0)
            if used + extra > self.max_summary_chars:
                truncated = True
                break
            out_lines.append(line)
            used += extra

        return SummaryResult(
            summary="\n".join(out_lines),
            truncated=truncated,
            redacted=any_redacted,
            dropped_duplicates=dropped_dupes,
            preserved_facts=list(facts[: len(out_lines)]),
        )
