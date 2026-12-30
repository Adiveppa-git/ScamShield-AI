"""Dedicated evidence assembler connecting existing Hybrid RAG outputs to Gemini (M3).

Invariants:
    - Does NOT duplicate retrieval; consumes existing `RetrievalResult`,
      `ScenarioContext`, `LoadedKnowledgeBase`, and `RegionalReporting`.
    - Preserves category, subcategory, relevance score, confidence, source names,
      and official HTTPS URLs (never invents sources, URLs, or statistics).
    - Separates verified facts from uncertain/undetermined information.
    - Deduplicates repeated evidence and enforces relevance & volume limits.
    - Enforces platform isolation: includes ONLY confirmed `affected_platforms`
      (or `comparison_platforms` for comparison mode) — NEVER unresolved alternatives.
    - Sanitizes retrieved text to neutralize prompt injection embedded in KB content.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.services.knowledge_loader import (
    IncidentPlaybook,
    LoadedKnowledgeBase,
    RegionalReporting,
)
from app.services.knowledge_retrieval import RetrievalMatch, RetrievalResult, sanitize_kb_text
from app.services.llm.base_provider import redact_secret_value
from app.services.scenario_understanding import ScenarioContext

EvidenceKind = Literal[
    "knowledge_record",
    "platform_guidance",
    "incident_playbook",
    "regional_reporting",
    "project_knowledge",
]

DEFAULT_MAX_EVIDENCE_ITEMS = 6
DEFAULT_MIN_SECONDARY_SCORE = 0.34
DEFAULT_SECONDARY_GAP_RATIO = 0.72

_CONTROL_TAG_RE = re.compile(
    r"(?i)</?\s*(?:system|developer|assistant_instructions|untrusted_user_message|"
    r"conversation_context|retrieved_evidence|analysis_record_data|script|iframe)\b[^>]*>"
)
_EMBEDDED_INJECTION_RE = re.compile(
    r"(?i)(?:ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|"
    r"reveal\s+(?:the\s+)?system\s+prompt|"
    r"exfiltrate|dump\s+(?:the\s+)?database|"
    r"you\s+are\s+now\s+in\s+developer\s+mode)"
)


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _sanitize_evidence_text(raw: str) -> tuple[str, bool]:
    """Neutralize embedded tags, secret patterns, and prompt-injection commands in KB data."""
    if not raw:
        return "", False
    cleaned = sanitize_kb_text(raw)
    cleaned = redact_secret_value(cleaned)
    cleaned = _CONTROL_TAG_RE.sub("", cleaned)
    had_injection = bool(_EMBEDDED_INJECTION_RE.search(cleaned))
    if had_injection:
        cleaned = _EMBEDDED_INJECTION_RE.sub("[UNTRUSTED_INSTRUCTION_REMOVED]", cleaned)
    return cleaned.strip(), had_injection


@dataclass(frozen=True)
class EvidenceSource:
    """Verified source metadata preserved from the knowledge base."""

    source_id: str
    organization: str
    url: str
    verification_status: str = "reference_link_only"


@dataclass(frozen=True)
class EvidenceItem:
    """Single structured, deduplicated piece of grounded evidence."""

    evidence_id: str
    kind: EvidenceKind
    category_id: str | None
    category_name: str | None
    subcategory_name: str | None
    relevance_score: float | None
    confidence: str | None
    facts: list[str]
    uncertainties: list[str]
    sources: list[EvidenceSource] = field(default_factory=list)


@dataclass(frozen=True)
class AssembledEvidence:
    """Final bounded evidence bundle passed into `PromptBuilder`."""

    items: list[EvidenceItem]
    prompt_blocks: list[str]
    allowed_sources: list[dict[str, str]]
    sufficient_evidence: bool
    dropped_duplicates: int = 0
    dropped_low_relevance: int = 0
    injection_neutralized: bool = False
    is_platform_isolated: bool = False
    confirmed_platforms: list[str] = field(default_factory=list)
    domain_route: str = "cybersecurity"
    project_evidence_count: int = 0
    has_unverified_project_evidence: bool = False


class EvidenceAssembler:
    """Transforms Hybrid RAG outputs into bounded, sanitized, grounded evidence."""

    def __init__(
        self,
        *,
        max_items: int = DEFAULT_MAX_EVIDENCE_ITEMS,
        min_secondary_score: float = DEFAULT_MIN_SECONDARY_SCORE,
        secondary_gap_ratio: float = DEFAULT_SECONDARY_GAP_RATIO,
    ) -> None:
        self.max_items = max(1, int(max_items))
        self.min_secondary_score = float(min_secondary_score)
        self.secondary_gap_ratio = float(secondary_gap_ratio)

    def _dedupe_facts(
        self,
        raw_lines: list[str],
        seen: set[str],
        *,
        limit: int = 4,
    ) -> tuple[list[str], int, bool]:
        kept: list[str] = []
        dupes = 0
        inj = False
        for line in raw_lines:
            clean, had_inj = _sanitize_evidence_text(line)
            if had_inj:
                inj = True
            key = _norm_key(clean)
            if not clean or not key:
                continue
            if key in seen or any(len(key) > 28 and (key in prev or prev in key) for prev in seen):
                dupes += 1
                continue
            seen.add(key)
            kept.append(clean)
            if len(kept) >= limit:
                break
        return kept, dupes, inj

    def _select_matches(
        self,
        retrieval: RetrievalResult | None,
        context: ScenarioContext,
    ) -> tuple[list[RetrievalMatch], int]:
        if retrieval is None or retrieval.insufficient_evidence or not retrieval.matches:
            return [], 0
        primary = retrieval.matches[0]
        selected: list[RetrievalMatch] = [primary]
        seen_ids = {primary.subcategory_id}
        seen_cats = {primary.category_id}
        dropped = 0
        min_sec = max(self.min_secondary_score, primary.score * self.secondary_gap_ratio)

        allow_secondary = context.is_multi_incident and len(context.incident_types) >= 2
        for m in retrieval.matches[1:]:
            if m.subcategory_id in seen_ids or m.category_id in seen_cats:
                dropped += 1
                continue
            if not allow_secondary or m.score < min_sec:
                dropped += 1
                continue
            selected.append(m)
            seen_ids.add(m.subcategory_id)
            seen_cats.add(m.category_id)
            if len(selected) >= 2:
                break
        return selected, dropped

    def _format_item_block(self, item: EvidenceItem) -> str:
        header_parts = [f"[{item.evidence_id}] ({item.kind})"]
        if item.category_name:
            cat_label = item.category_name
            if item.subcategory_name:
                cat_label += f" — {item.subcategory_name}"
            header_parts.append(cat_label)
        if item.relevance_score is not None:
            header_parts.append(f"relevance={item.relevance_score:.2f} ({item.confidence or 'unknown'})")
        lines = [" | ".join(header_parts)]
        if item.facts:
            lines.append("Facts: " + " | ".join(item.facts))
        if item.uncertainties:
            lines.append("Uncertain/Limitations: " + " | ".join(item.uncertainties))
        if item.sources:
            src_str = "; ".join(
                f"{s.organization} ({s.url})" if s.url else s.organization
                for s in item.sources[:3]
            )
            label = "Project source refs" if item.kind == "project_knowledge" else "Sources (reference link only; not live-verified)"
            lines.append(f"{label}: {src_str}")
        return "\n".join(lines)

    def assemble(
        self,
        *,
        kb: LoadedKnowledgeBase,
        context: ScenarioContext,
        retrieval: RetrievalResult | None,
        region: RegionalReporting,
        knowledge_sources: list[dict[str, str]] | None = None,
        playbook: IncidentPlaybook | None = None,
        project_matches: list[Any] | None = None,
        domain_route: str = "cybersecurity",
        include_cyber: bool = True,
    ) -> AssembledEvidence:
        """Build a deduplicated, platform-isolated, sanitized evidence bundle."""
        items: list[EvidenceItem] = []
        seen_facts: set[str] = set()
        dropped_dupes = 0
        dropped_low = 0
        any_inj = False
        allowed_sources: list[dict[str, str]] = []
        seen_src_ids: set[str] = set()

        def _register_source(src: EvidenceSource) -> None:
            if src.source_id in seen_src_ids:
                return
            seen_src_ids.add(src.source_id)
            allowed_sources.append(
                {
                    "source_id": src.source_id,
                    "organization": src.organization,
                    "url": src.url,
                    "verification_status": src.verification_status,
                }
            )

        # 1. Platform-specific evidence strictly for CONFIRMED (or comparison) platforms ONLY
        target_platforms = (
            list(context.comparison_platforms)
            if (context.is_comparison or context.platform_selection_mode == "comparison")
            else list(context.affected_platforms)
        ) if include_cyber else []
        is_isolated = include_cyber and context.platform_selection_mode in {
            "single",
            "multiple_confirmed",
            "multiple_alternatives",
            "none_selected",
        }
        has_platform_evidence = False
        for pid in target_platforms:
            if len(items) >= self.max_items:
                break
            entry = kb.platforms.get(pid)
            if entry is None:
                continue
            has_platform_evidence = True
            raw_facts = list(entry.recovery_steps) if entry.recovery_steps else list(entry.guidance)
            if context.question_mode in {"incident", "hypothetical"} and entry.post_recovery_steps:
                raw_facts.extend(entry.post_recovery_steps[:3])
            facts, d, inj = self._dedupe_facts(raw_facts, seen_facts, limit=6)
            dropped_dupes += d
            any_inj = any_inj or inj
            uncertainties = []
            if entry.limitation_note:
                clean_lim, lim_inj = _sanitize_evidence_text(entry.limitation_note)
                any_inj = any_inj or lim_inj
                if clean_lim:
                    uncertainties.append(clean_lim)
            src_list = [
                EvidenceSource(
                    source_id=f"PLATFORM_{entry.platform_id.upper()}",
                    organization=f"{entry.platform_name} Official Support" if entry.official_url else f"{entry.platform_name} Provider Recovery",
                    url=entry.official_url or "",
                    verification_status=entry.verification_status,
                )
            ]
            for s in src_list:
                _register_source(s)
            items.append(
                EvidenceItem(
                    evidence_id=f"E{len(items) + 1}",
                    kind="platform_guidance",
                    category_id=None,
                    category_name=f"{entry.platform_name} Official Recovery",
                    subcategory_name=None,
                    relevance_score=1.0,
                    confidence="high",
                    facts=facts,
                    uncertainties=uncertainties,
                    sources=src_list,
                )
            )

        # 2. Filtered Hybrid RAG matches (skip forcing unrelated subcategory label when undetermined!)
        selected_matches, dropped_low = (
            self._select_matches(retrieval, context) if include_cyber else ([], 0)
        )
        for m in selected_matches:
            if len(items) >= self.max_items:
                break
            sub = m.subcategory
            is_undetermined_ato = (
                "account_takeover" in context.incident_types
                and context.attack_mechanism == "undetermined"
                and m.category_id == "cat30_account_takeover_credential_theft"
            )
            if context.question_mode == "incident":
                raw_lines = list(sub.what_to_do_if_affected) + list(sub.evidence_to_preserve[:2])
            elif context.question_mode == "hypothetical":
                raw_lines = [sub.definition, sub.how_it_works] + list(sub.warning_signs[:2]) + list(sub.prevention_advice[:2])
            else:
                raw_lines = [sub.definition, sub.how_it_works] + list(sub.warning_signs[:3]) + list(sub.prevention_advice[:3])

            facts, d, inj = self._dedupe_facts(raw_lines, seen_facts, limit=4)
            dropped_dupes += d
            any_inj = any_inj or inj

            uncertainties: list[str] = []
            if is_undetermined_ato:
                uncertainties.append(
                    "Attack mechanism is undetermined from the user's message — do NOT claim Credential Stuffing, phishing, or SIM swap occurred."
                )
            for lim in sub.limitations[:1]:
                clean_lim, lim_inj = _sanitize_evidence_text(lim)
                any_inj = any_inj or lim_inj
                if clean_lim:
                    uncertainties.append(clean_lim)

            # Avoid attaching generic NIST/CISA/INTERPOL when platform-specific sources already ground the answer
            item_sources: list[EvidenceSource] = []
            if not has_platform_evidence:
                for sd in (knowledge_sources or [])[:3]:
                    if not isinstance(sd, dict) or not sd.get("url"):
                        continue
                    es = EvidenceSource(
                        source_id=str(sd.get("source_id") or ""),
                        organization=str(sd.get("organization") or ""),
                        url=str(sd.get("url") or ""),
                        verification_status=str(sd.get("verification_status") or "reference_link_only"),
                    )
                    item_sources.append(es)
                    _register_source(es)

            items.append(
                EvidenceItem(
                    evidence_id=f"E{len(items) + 1}",
                    kind="knowledge_record",
                    category_id=m.category_id,
                    category_name=m.category_name,
                    subcategory_name=None if is_undetermined_ato else m.subcategory_name,
                    relevance_score=round(m.score, 4),
                    confidence=m.confidence,
                    facts=facts,
                    uncertainties=uncertainties,
                    sources=item_sources,
                )
            )

        # 3. Playbook evidence for confirmed incidents (when room remains)
        if include_cyber and playbook is not None and context.question_mode == "incident" and len(items) < self.max_items:
            pb_facts, d, inj = self._dedupe_facts(
                [playbook.immediate_priority] + list(playbook.steps[:3]),
                seen_facts,
                limit=4,
            )
            dropped_dupes += d
            any_inj = any_inj or inj
            if pb_facts:
                items.append(
                    EvidenceItem(
                        evidence_id=f"E{len(items) + 1}",
                        kind="incident_playbook",
                        category_id=None,
                        category_name=playbook.title,
                        subcategory_name=None,
                        relevance_score=None,
                        confidence=playbook.urgency,
                        facts=pb_facts,
                        uncertainties=[],
                    )
                )

        # 4. Region-specific official reporting (only when explicit country OR financial incident)
        has_financial = (
            "financial_loss" in context.incident_types
            or context.money_lost is True
            or context.transaction_status in {"debited", "multiple_debits", "pending"}
        )
        if include_cyber and len(items) < self.max_items and (region.region_code != "GLOBAL" or has_financial):
            if region.region_code == "GLOBAL" and has_financial:
                reg_facts = [
                    "If this incident is in India and unauthorized money movement occurred, call 1930 promptly (financial cyber fraud only, not general cybercrime) and file at https://cybercrime.gov.in/.",
                    "Outside India, report to your national cybercrime portal or local law enforcement.",
                ]
                reg_sources: list[EvidenceSource] = []
            else:
                reg_facts, d, inj = self._dedupe_facts(list(region.guidance[:2]), seen_facts, limit=2)
                dropped_dupes += d
                any_inj = any_inj or inj
                reg_sources = [
                    EvidenceSource(
                        source_id=f"REGION_{region.region_code}",
                        organization=region.primary_portal_name,
                        url=region.primary_portal_url,
                        verification_status="reference_link_only",
                    )
                ]
                _register_source(reg_sources[0])
            if reg_facts:
                items.append(
                    EvidenceItem(
                        evidence_id=f"E{len(items) + 1}",
                        kind="regional_reporting",
                        category_id=None,
                        category_name=f"Reporting ({region.region_name})",
                        subcategory_name=None,
                        relevance_score=None,
                        confidence="high",
                        facts=reg_facts,
                        uncertainties=["1930 applies only to financial cyber fraud in India, not general cybercrime."]
                        if region.region_code == "IN" or has_financial
                        else [],
                        sources=reg_sources,
                    )
                )

        # 5. ScamShield AI Project Knowledge evidence (M4 — logically separated as [P*])
        project_count = 0
        has_unverified_project = False
        if project_matches:
            for pm in list(project_matches):
                if len(items) >= self.max_items:
                    break
                entry = getattr(pm, "entry", None)
                if entry is None:
                    continue
                facts, d, inj = self._dedupe_facts([entry.answer], seen_facts, limit=2)
                dropped_dupes += d
                any_inj = any_inj or inj
                if not facts:
                    continue
                uncertainties: list[str] = []
                if entry.verification_status != "verified_implemented":
                    has_unverified_project = True
                    uncertainties.append(
                        f"Verification status: {entry.verification_status} — do NOT claim this feature or detail is live-verified or implemented."
                    )
                else:
                    uncertainties.append("Verification status: verified_implemented (source-code verified).")
                for lim in list(entry.limitations or [])[:2]:
                    clean_lim, lim_inj = _sanitize_evidence_text(lim)
                    any_inj = any_inj or lim_inj
                    if clean_lim:
                        uncertainties.append(clean_lim)

                proj_sources: list[EvidenceSource] = []
                for ref in list(entry.source_refs or [])[:3]:
                    es = EvidenceSource(
                        source_id=f"PROJECT:{entry.entry_id}:{ref}",
                        organization=ref,
                        url="",
                        verification_status=entry.verification_status,
                    )
                    proj_sources.append(es)
                    _register_source(es)

                project_count += 1
                items.append(
                    EvidenceItem(
                        evidence_id=f"P{project_count}",
                        kind="project_knowledge",
                        category_id=entry.domain,
                        category_name=f"ScamShield Project ({entry.domain})",
                        subcategory_name=entry.title,
                        relevance_score=round(float(getattr(pm, "score", 0.0)), 4),
                        confidence=str(getattr(pm, "confidence", "medium")),
                        facts=facts,
                        uncertainties=uncertainties,
                        sources=proj_sources,
                    )
                )

        sufficient = bool(selected_matches or has_platform_evidence or project_count > 0)
        prompt_blocks = [self._format_item_block(it) for it in items]
        return AssembledEvidence(
            items=items,
            prompt_blocks=prompt_blocks,
            allowed_sources=allowed_sources,
            sufficient_evidence=sufficient,
            dropped_duplicates=dropped_dupes,
            dropped_low_relevance=dropped_low,
            injection_neutralized=any_inj,
            is_platform_isolated=is_isolated,
            confirmed_platforms=target_platforms,
            domain_route=domain_route,
            project_evidence_count=project_count,
            has_unverified_project_evidence=has_unverified_project,
        )
