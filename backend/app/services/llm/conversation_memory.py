"""Privacy-preserving, ephemeral, bounded conversational memory manager (M5).

Design rationale:
    - Existing ScamShield AI MongoDB stores ONLY `users` and `analysis_history`
      (no permanent chat transcript collection). M5 intentionally keeps memory
      in-process, TTL-expiring, bounded, and strictly keyed by `(user_id, session_id)`
      so credentials/transcripts are never permanently persisted and cross-user
      leakage is structurally impossible.
    - Integrates with (never replaces or weakens) `conversation_context.py`
      platform-isolation rules: alternative platforms are NEVER promoted into
      `confirmed_platforms`.
    - Zero circular imports (never imports `assistant_service.py`).
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Sequence

from app.services.assistant_security import detect_prompt_injection
from app.services.conversation_context import (
    ConversationState,
    build_conversation_state,
)
from app.services.llm.context_summarizer import ContextSummarizer, DEFAULT_MAX_SUMMARY_CHARS
from app.services.llm.memory_sanitizer import sanitize_memory_text

DEFAULT_MAX_RECENT_TURNS = 6
DEFAULT_MAX_MEMORY_TTL_SECONDS = 1800.0  # 30 minutes
DEFAULT_MAX_SESSIONS = 256

_FOLLOWUP_ANAPHORA_RE = re.compile(
    r"(?i)\b(?:it|its|it's|that|this|those|them|these|same\s+one|what\s+(?:should|do)\s+i\s+do\s+next|"
    r"how\s+(?:do|can)\s+i\s+(?:secure|protect|fix|recover|stop|verify|check)\s+it|"
    r"which\s+(?:model|algorithm|dataset|method)\s+does\s+it\s+use|"
    r"what\s+are\s+(?:its|the)\s+(?:warning\s+signs|signs|risks|limitations|symptoms|steps))\b"
)

_ENTITY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("payment link", re.compile(r"(?i)\bpayment\s+links?\b")),
    ("suspicious link", re.compile(r"(?i)\bsuspicious\s+(?:links?|urls?)\b")),
    ("suspicious message", re.compile(r"(?i)\bsuspicious\s+(?:messages?|sms|texts?)\b")),
    ("verification code", re.compile(r"(?i)\b(?:verification\s+codes?|otp|6[- ]digit\s+code)\b")),
    ("unknown login", re.compile(r"(?i)\b(?:unknown\s+login|unfamiliar\s+login|unauthorized\s+login)\b")),
    ("qr code", re.compile(r"(?i)\bqr[\s-]?codes?\b")),
    ("bank debit", re.compile(r"(?i)\b(?:money\s+deducted|unauthorized\s+(?:debit|transaction)|bank\s+debit)\b")),
    ("malicious apk", re.compile(r"(?i)\b(?:malicious\s+apk|unknown\s+apk|suspicious\s+app)\b")),
]

_TOPIC_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("phishing", re.compile(r"(?i)\bphishing\b")),
    ("malicious urls", re.compile(r"(?i)\b(?:malicious\s+urls?|url\s+detection|suspicious\s+urls?|/detect/url)\b")),
    ("email detection", re.compile(r"(?i)\b(?:email\s+detection|phishing\s+emails?|/detect/email)\b")),
    ("message detection", re.compile(r"(?i)\b(?:message\s+detection|scam\s+messages?|/detect/message)\b")),
    ("qr code scams", re.compile(r"(?i)\bqr[\s-]?code\s+scams?\b")),
    ("ransomware", re.compile(r"(?i)\bransomware\b")),
    ("whatsapp", re.compile(r"(?i)\bwhatsapp\b")),
    ("instagram", re.compile(r"(?i)\binstagram\b")),
    ("facebook", re.compile(r"(?i)\bfacebook\b")),
    ("account takeover", re.compile(r"(?i)\b(?:account\s+takeover|hacked|compromised)\b")),
    ("analysis history", re.compile(r"(?i)\banalysis\s+history\b")),
]

_EXPLICIT_NEW_TOPIC_RE = re.compile(
    r"(?i)\b(?:different\s+(?:question|topic)|new\s+topic|unrelated|by\s+the\s+way|now\s+about|forget\s+that)\b"
)

_STANDALONE_EDUCATIONAL_RE = re.compile(
    r"(?i)^\s*(?:"
    r"what(?:'s|\s+is|\s+are)|explain|define|compare|difference(?:s)?\s+between|tell\s+me\s+about|how\s+does|"
    r"how\s+(?:do|can)\s+(?:hackers?|attackers?|cybercriminals?|scammers?|fraudsters?|criminals?|phishing)|"
    r"how\s+(?:can|do|should)\s+i\s+(?:learn|study|practice)\s+(?:ethical\s+hacking|cybersecurity|pentesting|penetration\s+testing)|"
    r"how\s+(?:can|do|should)\s+i\s+(?:protect|secure|harden|safeguard|lock\s+down|defend|prevent)\b"
    r")"
)
_PREVENTIVE_PROTECT_RE = re.compile(
    r"(?i)^\s*how\s+(?:can|do|should)\s+i\s+(?:protect|secure|harden|safeguard|lock\s+down|defend|prevent)\b"
)
_EXPLICIT_FOLLOWUP_REF_RE = re.compile(
    r"(?i)\b(?:it|its|it's|that|this|those|them|these|same\s+one|my\s+(?:account|instagram|facebook|whatsapp|gmail|email|phone)|that\s+account)\b"
)


@dataclass(frozen=True)
class MemoryTurn:
    """Single sanitized, bounded conversation turn held in ephemeral memory."""

    role: str
    content: str


@dataclass
class SessionMemoryRecord:
    """Mutable per-(user_id, session_id) conversational memory state."""

    user_id: str
    session_id: str
    recent_turns: list[MemoryTurn] = field(default_factory=list)
    summary: str = ""
    topic: str | None = None
    last_domain_route: str | None = None
    confirmed_platforms: list[str] = field(default_factory=list)
    alternative_platforms: list[str] = field(default_factory=list)
    comparison_platforms: list[str] = field(default_factory=list)
    incident_types: list[str] = field(default_factory=list)
    entities: list[str] = field(default_factory=list)
    user_clarifications: list[str] = field(default_factory=list)
    pending_clarification: str | None = None
    updated_at: float = 0.0
    expires_at: float = 0.0


@dataclass(frozen=True)
class FollowupResolution:
    """Enriched query + optional inherited domain/topic for follow-up turns."""

    effective_query: str
    used_memory: bool
    inherited_domain: str | None = None
    inherited_topic: str | None = None
    resolved_entities: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MemoryContextSnapshot:
    """Read-only privacy-safe context snapshot passed into `PromptBuilder`."""

    summary: str
    recent_turns: list[MemoryTurn]
    topic: str | None
    last_domain_route: str | None
    confirmed_platforms: list[str]
    incident_types: list[str]
    entities: list[str]
    pending_clarification: str | None
    user_clarifications: list[str]

    def to_prompt_metadata(self) -> dict[str, Any]:
        """Return compact structured metadata for delimited prompt context."""
        meta: dict[str, Any] = {}
        if self.topic:
            meta["topic"] = self.topic
        if self.last_domain_route:
            meta["last_domain"] = self.last_domain_route
        if self.confirmed_platforms:
            meta["confirmed_platforms"] = list(self.confirmed_platforms)
        if self.incident_types:
            meta["incident_types"] = list(self.incident_types)
        if self.entities:
            meta["entities"] = list(self.entities)
        if self.pending_clarification:
            meta["pending_clarification"] = self.pending_clarification
        if self.user_clarifications:
            meta["user_clarifications"] = list(self.user_clarifications[-3:])
        return meta


def _extract_entities(text: str) -> list[str]:
    hits: list[str] = []
    for label, pat in _ENTITY_PATTERNS:
        if pat.search(text or ""):
            hits.append(label)
    return hits


def _extract_topic(text: str) -> str | None:
    for label, pat in _TOPIC_PATTERNS:
        if pat.search(text or ""):
            return label
    return None


class ConversationMemoryManager:
    """Thread-safe, TTL-expiring, user/session-isolated ephemeral memory store."""

    def __init__(
        self,
        *,
        max_recent_turns: int = DEFAULT_MAX_RECENT_TURNS,
        max_summary_chars: int = DEFAULT_MAX_SUMMARY_CHARS,
        ttl_seconds: float = DEFAULT_MAX_MEMORY_TTL_SECONDS,
        max_sessions: int = DEFAULT_MAX_SESSIONS,
        summarizer: ContextSummarizer | None = None,
    ) -> None:
        self.max_recent_turns = max(2, int(max_recent_turns))
        self.ttl_seconds = max(1.0, float(ttl_seconds))
        self.max_sessions = max(1, int(max_sessions))
        self.summarizer = summarizer or ContextSummarizer(max_summary_chars=max_summary_chars)
        self._lock = threading.Lock()
        self._sessions: dict[tuple[str, str], SessionMemoryRecord] = {}

    def _evict_expired_locked(self, now: float) -> None:
        expired = [k for k, rec in self._sessions.items() if rec.expires_at <= now]
        for k in expired:
            del self._sessions[k]
        # Bound total in-process memory usage (evict oldest updated sessions first)
        while len(self._sessions) > self.max_sessions:
            oldest_key = min(self._sessions.items(), key=lambda item: item[1].updated_at)[0]
            del self._sessions[oldest_key]

    def _get_or_create_locked(
        self,
        user_id: str,
        session_id: str,
        now: float,
    ) -> SessionMemoryRecord:
        self._evict_expired_locked(now)
        key = (user_id, session_id)
        rec = self._sessions.get(key)
        if rec is None or rec.expires_at <= now:
            rec = SessionMemoryRecord(
                user_id=user_id,
                session_id=session_id,
                updated_at=now,
                expires_at=now + self.ttl_seconds,
            )
            self._sessions[key] = rec
        return rec

    def _compact_locked(
        self,
        rec: SessionMemoryRecord,
        *,
        known_secrets: tuple[str, ...] = (),
    ) -> None:
        """Replace older turns with a bounded extractive summary when turn limit is exceeded."""
        if len(rec.recent_turns) <= self.max_recent_turns:
            return
        overflow_count = len(rec.recent_turns) - self.max_recent_turns
        evicted = rec.recent_turns[:overflow_count]
        rec.recent_turns = rec.recent_turns[overflow_count:]
        res = self.summarizer.summarize(
            turns=[(t.role, t.content) for t in evicted],
            confirmed_platforms=rec.confirmed_platforms,
            alternative_platforms=rec.alternative_platforms,
            incident_types=rec.incident_types,
            topic=rec.topic,
            entities=rec.entities,
            pending_clarification=rec.pending_clarification,
            prior_summary=rec.summary,
            known_secrets=known_secrets,
        )
        rec.summary = res.summary

    def sync_from_history(
        self,
        *,
        user_id: str,
        session_id: str = "default",
        conversation_history: Sequence[Any] | None = None,
        conv_state: ConversationState | None = None,
        now: float | None = None,
        known_secrets: tuple[str, ...] = (),
    ) -> MemoryContextSnapshot:
        """Hydrate/sync ephemeral session memory from validated, redacted history."""
        ts = time.monotonic() if now is None else float(now)
        state = conv_state or build_conversation_state(list(conversation_history or []))

        with self._lock:
            rec = self._get_or_create_locked(user_id, session_id, ts)

            if conversation_history:
                sanitized_turns: list[MemoryTurn] = []
                extracted_entities: list[str] = []
                latest_topic: str | None = None
                for turn in conversation_history:
                    role = getattr(turn, "role", None) or (turn.get("role") if isinstance(turn, dict) else None)
                    raw = getattr(turn, "content", None) or (turn.get("content") if isinstance(turn, dict) else "")
                    if role not in {"user", "assistant"} or not isinstance(raw, str):
                        continue
                    if role == "user" and detect_prompt_injection(raw):
                        continue
                    san = sanitize_memory_text(raw, max_length=1000, known_secrets=known_secrets)
                    if san.injection_detected or not san.text:
                        continue
                    sanitized_turns.append(MemoryTurn(role=role, content=san.text))
                    if role == "user":
                        extracted_entities.extend(_extract_entities(san.text))
                        t_hit = _extract_topic(san.text)
                        if t_hit:
                            latest_topic = t_hit

                # Rebuild deterministically from supplied history (prevents stale cross-turn leaks)
                rec.recent_turns = sanitized_turns
                rec.entities = list(dict.fromkeys(extracted_entities))[-8:]
                rec.topic = latest_topic
                rec.summary = ""
                # Strictly preserve platform-isolation invariants from ConversationState
                rec.confirmed_platforms = list(state.affected_platforms)
                rec.alternative_platforms = list(state.alternative_platforms)
                rec.comparison_platforms = list(state.comparison_platforms)
                rec.incident_types = list(state.incident_types)
                rec.pending_clarification = state.pending_clarification
                self._compact_locked(rec, known_secrets=known_secrets)
                rec.updated_at = ts
                rec.expires_at = ts + self.ttl_seconds

            return self._snapshot(rec)

    def record_turn(
        self,
        *,
        user_id: str,
        session_id: str = "default",
        user_message: str,
        assistant_reply: str,
        confirmed_platforms: Sequence[str] | None = None,
        alternative_platforms: Sequence[str] | None = None,
        comparison_platforms: Sequence[str] | None = None,
        incident_types: Sequence[str] | None = None,
        pending_clarification: str | None = None,
        domain_route: str | None = None,
        clarification_selected: str | None = None,
        now: float | None = None,
        known_secrets: tuple[str, ...] = (),
    ) -> MemoryContextSnapshot:
        """Append one sanitized turn and update bounded memory & summary."""
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            rec = self._get_or_create_locked(user_id, session_id, ts)
            u_san = sanitize_memory_text(user_message, max_length=1000, known_secrets=known_secrets)
            a_san = sanitize_memory_text(assistant_reply, max_length=1000, known_secrets=known_secrets)

            if not u_san.injection_detected and u_san.text:
                rec.recent_turns.append(MemoryTurn(role="user", content=u_san.text))
                rec.entities = list(dict.fromkeys(rec.entities + _extract_entities(u_san.text)))[-8:]
                t_hit = _extract_topic(u_san.text)
                if t_hit:
                    rec.topic = t_hit
            if not a_san.injection_detected and a_san.text:
                rec.recent_turns.append(MemoryTurn(role="assistant", content=a_san.text))

            if confirmed_platforms is not None:
                rec.confirmed_platforms = list(dict.fromkeys(confirmed_platforms))
            if alternative_platforms is not None:
                rec.alternative_platforms = list(dict.fromkeys(alternative_platforms))
            if comparison_platforms is not None:
                rec.comparison_platforms = list(dict.fromkeys(comparison_platforms))
            if incident_types is not None:
                rec.incident_types = list(dict.fromkeys(incident_types))
            rec.pending_clarification = pending_clarification
            if domain_route:
                rec.last_domain_route = domain_route
            if clarification_selected:
                clean_cl = sanitize_memory_text(clarification_selected, max_length=120).text
                if clean_cl:
                    rec.user_clarifications = list(dict.fromkeys(rec.user_clarifications + [clean_cl]))[-5:]

            self._compact_locked(rec, known_secrets=known_secrets)
            rec.updated_at = ts
            rec.expires_at = ts + self.ttl_seconds
            return self._snapshot(rec)

    def get_snapshot(
        self,
        *,
        user_id: str,
        session_id: str = "default",
        now: float | None = None,
    ) -> MemoryContextSnapshot | None:
        """Return active non-expired memory snapshot strictly for `(user_id, session_id)`."""
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            self._evict_expired_locked(ts)
            rec = self._sessions.get((user_id, session_id))
            if rec is None or rec.expires_at <= ts:
                return None
            return self._snapshot(rec)

    def reset(self, *, user_id: str, session_id: str | None = None) -> int:
        """Reset one session or all sessions belonging strictly to `user_id`."""
        with self._lock:
            if session_id is not None:
                return 1 if self._sessions.pop((user_id, session_id), None) is not None else 0
            keys = [k for k in self._sessions if k[0] == user_id]
            for k in keys:
                del self._sessions[k]
            return len(keys)

    def clear_all(self) -> None:
        """Clear all in-process memory (intended for unit/integration tests)."""
        with self._lock:
            self._sessions.clear()

    @staticmethod
    def _snapshot(rec: SessionMemoryRecord) -> MemoryContextSnapshot:
        return MemoryContextSnapshot(
            summary=rec.summary,
            recent_turns=list(rec.recent_turns),
            topic=rec.topic,
            last_domain_route=rec.last_domain_route,
            confirmed_platforms=list(rec.confirmed_platforms),
            incident_types=list(rec.incident_types),
            entities=list(rec.entities),
            pending_clarification=rec.pending_clarification,
            user_clarifications=list(rec.user_clarifications),
        )


def resolve_followup_with_memory(
    message: str,
    snapshot: MemoryContextSnapshot | None,
) -> FollowupResolution:
    """Resolve anaphoric or elliptical follow-ups strictly from sanitized memory.

    Covers:
        - WhatsApp hacked -> "I cannot receive the verification code." -> "What should I do next?"
        - Suspicious message -> "It contains a payment link." -> "Should I open it?"
        - Instagram compromised -> "unknown login" -> "How do I secure it?"
        - "Explain phishing." -> "What are its warning signs?"
        - "How does ScamShield detect malicious URLs?" -> "Which model does it use?"
    """
    cleaned = (message or "").strip()
    if snapshot is None or not cleaned or detect_prompt_injection(cleaned):
        return FollowupResolution(effective_query=cleaned, used_memory=False)
    if _EXPLICIT_NEW_TOPIC_RE.search(cleaned):
        return FollowupResolution(effective_query=cleaned, used_memory=False)
    # Never contaminate standalone educational/preventive/comparison questions
    # (e.g. "What is SQL injection?", "Explain XSS.", "How can I protect my Instagram account?")
    # with stale prior incident topics or platforms.
    if _PREVENTIVE_PROTECT_RE.search(cleaned):
        return FollowupResolution(effective_query=cleaned, used_memory=False)
    if _STANDALONE_EDUCATIONAL_RE.search(cleaned) and not _EXPLICIT_FOLLOWUP_REF_RE.search(cleaned):
        return FollowupResolution(effective_query=cleaned, used_memory=False)

    has_anaphora = bool(_FOLLOWUP_ANAPHORA_RE.search(cleaned))
    is_short = len(cleaned.split()) <= 8
    if not (has_anaphora or is_short):
        return FollowupResolution(effective_query=cleaned, used_memory=False)

    # Check if the follow-up is about the ScamShield ML model/algorithm used for the prior topic
    if re.search(r"(?i)\bwhich\s+(?:model|algorithm|dataset|classifier)\s+does\s+it\s+use\b", cleaned):
        if snapshot.topic or snapshot.last_domain_route in {"scamshield_project", "mixed"}:
            topic = snapshot.topic or "ScamShield detection"
            return FollowupResolution(
                effective_query=f"{cleaned} ({topic}; ScamShield AI)",
                used_memory=True,
                inherited_domain="scamshield_project",
                inherited_topic=topic,
                resolved_entities=list(snapshot.entities),
            )

    context_parts: list[str] = []
    if snapshot.confirmed_platforms:
        context_parts.append(" ".join(snapshot.confirmed_platforms[:2]))
    if snapshot.topic and snapshot.topic not in (snapshot.confirmed_platforms or []):
        context_parts.append(snapshot.topic)
    if snapshot.entities:
        context_parts.append(", ".join(snapshot.entities[:3]))
    if snapshot.incident_types and not context_parts:
        context_parts.append(" ".join(t.replace("_", " ") for t in snapshot.incident_types[:2]))

    if not context_parts:
        return FollowupResolution(effective_query=cleaned, used_memory=False)

    return FollowupResolution(
        effective_query=f"{cleaned} ({'; '.join(context_parts)})"[:1000],
        used_memory=True,
        inherited_domain=snapshot.last_domain_route if has_anaphora else None,
        inherited_topic=snapshot.topic,
        resolved_entities=list(snapshot.entities),
    )


_DEFAULT_MEMORY_MANAGER = ConversationMemoryManager()


def get_conversation_memory_manager() -> ConversationMemoryManager:
    """Return process-wide singleton ephemeral `ConversationMemoryManager`."""
    return _DEFAULT_MEMORY_MANAGER
