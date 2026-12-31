"""ScamShield AI — Phase 5C AI-Assisted Human Annotation Interface (Streamlit).

Launch from repository root:
    streamlit run backend/datasets/processed/message_v3/india_sms/phase5c_annotation/annotation_app/app.py

Key integrity guarantees:
- Blind source input: reads ONLY reviewer_a_annotation.csv (NEVER reads phase5b_reference_lookup.csv
  or raw spam/ham labels).
- Never overwrites reviewer_a_annotation.xlsx, reviewer_a_annotation.csv, or reviewer_b_annotation.*.
- AI suggestions are strictly labeled AI_SUGGESTION and are NEVER automatically saved as human decisions.
- Human-approved decisions save to ../reviewer_a_annotation_completed.csv (and optional .xlsx export).
- Separate AI suggestions export writes to ../ai_suggestions_separate.csv.
"""

from __future__ import annotations

import os
import sys

import streamlit as st

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PHASE5C_DIR = os.path.dirname(APP_DIR)
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from storage import (  # noqa: E402
    append_human_audit_event,
    export_ai_suggestions_csv,
    export_human_decisions_xlsx,
    load_source_and_decisions,
    load_taxonomy,
    save_human_decisions_csv,
    valid_subcategories_for,
    validate_human_decision,
)
from suggestion_engine import generate_ai_suggestion  # noqa: E402

SOURCE_CSV = os.path.join(PHASE5C_DIR, "reviewer_a_annotation.csv")
TAXONOMY_JSON = os.path.join(PHASE5C_DIR, "annotation_taxonomy_v1.json")
COMPLETED_CSV = os.path.join(PHASE5C_DIR, "reviewer_a_annotation_completed.csv")
COMPLETED_XLSX = os.path.join(PHASE5C_DIR, "reviewer_a_annotation_completed.xlsx")
AI_EXPORT_CSV = os.path.join(PHASE5C_DIR, "ai_suggestions_separate.csv")
AUDIT_LOG_JSONL = os.path.join(PHASE5C_DIR, "reviewer_a_human_audit_log.jsonl")

st.set_page_config(
    page_title="ScamShield AI — Phase 5C Annotation",
    page_icon="🛡️",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def _load_static_taxonomy() -> dict:
    return load_taxonomy(TAXONOMY_JSON)


@st.cache_data(show_spinner=False)
def _precompute_ai_suggestions(records_sig: tuple[tuple[str, str, str, str], ...]) -> dict[str, dict]:
    return {
        rid: generate_ai_suggestion(txt, urls, lang)
        for rid, txt, urls, lang in records_sig
    }


def _init_state():
    if "rows" not in st.session_state:
        rows, _ = load_source_and_decisions(SOURCE_CSV, COMPLETED_CSV)
        st.session_state["rows"] = rows
    if "current_idx" not in st.session_state:
        # Start on first pending row for smooth resume
        first_pending = next((i for i, r in enumerate(st.session_state["rows"]) if r["review_status"] == "pending"), 0)
        st.session_state["current_idx"] = first_pending
    if "reviewer_id" not in st.session_state:
        st.session_state["reviewer_id"] = "REV_01"
    if "loaded_rid" not in st.session_state:
        st.session_state["loaded_rid"] = None
    if "decision_mode" not in st.session_state:
        st.session_state["decision_mode"] = "manual"
    if "flash_msg" not in st.session_state:
        st.session_state["flash_msg"] = None


def _sync_form_to_record(rec: dict, force: bool = False):
    rid = rec["source_record_id"]
    if force or st.session_state.get("loaded_rid") != rid:
        st.session_state["loaded_rid"] = rid
        st.session_state["form_primary"] = rec["primary_label"] if rec["primary_label"] in ("scam", "legitimate", "uncertain") else None
        st.session_state["form_subcat"] = rec["subcategory"] or ""
        st.session_state["form_conf"] = rec["evidence_confidence"] if rec["evidence_confidence"] in ("high", "medium", "low") else None
        st.session_state["form_reason"] = rec["reason"] or ""
        st.session_state["form_status"] = (
            rec["review_status"]
            if rec["review_status"] in ("completed", "needs_adjudication", "skipped_unclear")
            else "completed"
        )
        st.session_state["decision_mode"] = "manual"


def _compute_stats(rows: list[dict]) -> dict[str, int]:
    return {
        "total": len(rows),
        "completed": sum(1 for r in rows if r["review_status"] == "completed"),
        "pending": sum(1 for r in rows if r["review_status"] == "pending"),
        "needs_adjudication": sum(1 for r in rows if r["review_status"] == "needs_adjudication"),
        "skipped_unclear": sum(1 for r in rows if r["review_status"] == "skipped_unclear"),
        "scam": sum(1 for r in rows if r["primary_label"] == "scam" and r["review_status"] != "pending"),
        "legitimate": sum(1 for r in rows if r["primary_label"] == "legitimate" and r["review_status"] != "pending"),
        "uncertain": sum(1 for r in rows if r["primary_label"] == "uncertain" and r["review_status"] != "pending"),
    }


def main():
    taxonomy = _load_static_taxonomy()
    _init_state()
    rows: list[dict] = st.session_state["rows"]

    sig = tuple((r["source_record_id"], r["text_anonymized"], r["url_tokens_present"], r["language_tag"]) for r in rows)
    ai_map = _precompute_ai_suggestions(sig)
    stats = _compute_stats(rows)

    # --- Sidebar ---
    with st.sidebar:
        st.title("🛡️ Phase 5C Review")
        reviewer_id = st.text_input("Reviewer ID", key="reviewer_id", help="Keep one consistent unique ID across all 780 rows (default: REV_01).")
        if reviewer_id.strip().upper() == "REV_02":
            st.warning("REV_02 is typically reserved for Reviewer B. Confirm your Reviewer ID.")

        st.divider()
        st.subheader("Human Progress")
        pct = stats["completed"] / stats["total"] if stats["total"] else 0.0
        st.progress(pct, text=f"{stats['completed']} / {stats['total']} completed ({pct*100:.1f}%)")
        c1, c2 = st.columns(2)
        c1.metric("Completed", stats["completed"])
        c2.metric("Pending", stats["pending"])
        c3, c4, c5 = st.columns(3)
        c3.metric("Scam", stats["scam"])
        c4.metric("Legit", stats["legitimate"])
        c5.metric("Uncert.", stats["uncertain"])
        if stats["needs_adjudication"] or stats["skipped_unclear"]:
            st.caption(f"Needs adj: {stats['needs_adjudication']} · Skipped: {stats['skipped_unclear']}")

        st.divider()
        st.subheader("Search & Filter")
        show_ai = st.toggle("Show AI suggestions", value=True, help="Optional helper tagged AI_SUGGESTION. Never saved automatically.")
        status_filter = st.selectbox("Review status", ["All", "pending", "completed", "needs_adjudication", "skipped_unclear"])
        human_lbl_filter = st.selectbox("Human label", ["All", "blank", "scam", "legitimate", "uncertain"])
        ai_lbl_filter = st.selectbox("AI suggestion label", ["All", "scam", "legitimate", "uncertain"])
        search_q = st.text_input("Search ID or text", placeholder="e.g. r0144 or OTP or Airtel")

        filtered_indices = []
        sq = search_q.strip().lower()
        for i, r in enumerate(rows):
            if status_filter != "All" and r["review_status"] != status_filter:
                continue
            hl = r["primary_label"] or "blank"
            if human_lbl_filter != "All" and hl != human_lbl_filter:
                continue
            al = ai_map[r["source_record_id"]]["suggested_primary_label"]
            if ai_lbl_filter != "All" and al != ai_lbl_filter:
                continue
            if sq and sq not in r["source_record_id"].lower() and sq not in r["text_anonymized"].lower():
                continue
            filtered_indices.append(i)

        st.caption(f"Matching records: **{len(filtered_indices)}** / {len(rows)}")
        if filtered_indices:
            if st.session_state["current_idx"] not in filtered_indices:
                st.session_state["current_idx"] = filtered_indices[0]
            jump_choice = st.number_input(
                "Jump to record # (1–780)",
                min_value=1,
                max_value=len(rows),
                value=st.session_state["current_idx"] + 1,
                step=1,
            )
            if jump_choice - 1 != st.session_state["current_idx"]:
                st.session_state["current_idx"] = int(jump_choice - 1)
                st.session_state["loaded_rid"] = None
                st.rerun()

            if st.button("Jump to next pending", use_container_width=True):
                nxt = next((i for i in range(st.session_state["current_idx"] + 1, len(rows)) if rows[i]["review_status"] == "pending"), None)
                if nxt is None:
                    nxt = next((i for i in range(len(rows)) if rows[i]["review_status"] == "pending"), None)
                if nxt is not None:
                    st.session_state["current_idx"] = nxt
                    st.session_state["loaded_rid"] = None
                    st.rerun()
                else:
                    st.info("No pending records remain.")

        st.divider()
        st.subheader("Export & Files")
        st.caption("Original blank templates & Reviewer B workbook are NEVER modified.")
        if st.button("Export completed CSV", use_container_width=True):
            save_human_decisions_csv(rows, COMPLETED_CSV)
            st.success("Saved reviewer_a_annotation_completed.csv")
        if st.button("Export completed Excel (.xlsx)", use_container_width=True):
            save_human_decisions_csv(rows, COMPLETED_CSV)
            export_human_decisions_xlsx(rows, taxonomy, COMPLETED_XLSX)
            st.success("Saved reviewer_a_annotation_completed.xlsx")
        if st.button("Export separate AI_SUGGESTION CSV", use_container_width=True):
            export_ai_suggestions_csv(rows, ai_map, AI_EXPORT_CSV)
            st.info("Saved ai_suggestions_separate.csv (NOT human decisions).")

    # --- Header Banner ---
    st.markdown("### ScamShield AI — Phase 5C Human Annotation Interface")
    if stats["completed"] == 0 and stats["needs_adjudication"] == 0 and stats["skipped_unclear"] == 0:
        st.info("Status: **AI_ASSISTED_INTERFACE_READY_HUMAN_REVIEW_PENDING** — Zero human decisions saved yet. AI suggestions are optional helpers and are never saved automatically.")
    else:
        st.caption(f"Output file: `reviewer_a_annotation_completed.csv` · Saved human reviews: **{stats['completed']}** / {stats['total']} · Pending: **{stats['pending']}**")

    if st.session_state["flash_msg"]:
        kind, msg = st.session_state["flash_msg"]
        st.session_state["flash_msg"] = None
        if kind == "success":
            st.success(msg)
        elif kind == "warning":
            st.warning(msg)
        else:
            st.info(msg)

    if not filtered_indices:
        st.warning("No records match your current search/filter settings. Clear filters in the sidebar.")
        return

    cur_idx = st.session_state["current_idx"]
    pos_in_filtered = filtered_indices.index(cur_idx) if cur_idx in filtered_indices else 0
    rec = rows[cur_idx]
    rid = rec["source_record_id"]
    ai_s = ai_map[rid]
    _sync_form_to_record(rec)

    # --- Record Header & Anonymized Message ---
    st.markdown(f"#### Message **{cur_idx + 1}** of **{len(rows)}** · `{rid}` *(filtered {pos_in_filtered + 1}/{len(filtered_indices)})*")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.caption(f"Raw row: `{rec['raw_row_number']}`")
    m2.caption(f"Group: `{rec['group_key']}`")
    m3.caption(f"Lang: `{rec['language_tag']}`")
    m4.caption(f"URL tokens: `{rec['url_tokens_present'] or 'none'}`")
    m5.caption(f"Status: **`{rec['review_status']}`**")

    st.text_area(
        "Anonymized SMS text (read-only — never visit URLs)",
        value=rec["text_anonymized"],
        height=130,
        disabled=True,
        key=f"txt_disp_{rid}",
    )

    if rec["pii_masked_types"]:
        st.caption(f"Masked entities present: `{rec['pii_masked_types']}`")

    # --- Optional AI Suggestion Panel ---
    if show_ai:
        with st.container(border=True):
            st.markdown("##### 🤖 `AI_SUGGESTION` *(Optional helper — NOT a human annotation)*")
            sc1, sc2, sc3 = st.columns(3)
            sc1.markdown(f"**Suggested label:** `{ai_s['suggested_primary_label']}`")
            sc2.markdown(f"**Suggested subcategory:** `{ai_s['suggested_subcategory']}`")
            sc3.markdown(f"**Confidence:** `{ai_s['confidence']}`")
            terms = ai_s["matched_evidence_terms"]
            st.markdown("**Observable words/phrases:** " + (", ".join(f"`{t}`" for t in terms) if terms else "_none matched_"))
            st.markdown(f"**Explanation:** {ai_s['explanation']}")
            st.caption(f"⚠️ {ai_s['caveat']} *(Engine: `{ai_s['engine_type']}` · Zero raw labels, zero Phase 5B reference labels, zero URL visits.)*")
            if st.button("Copy AI suggestion into form (review before saving)", key=f"copy_ai_{rid}"):
                st.session_state["form_primary"] = ai_s["suggested_primary_label"]
                st.session_state["form_subcat"] = ai_s["suggested_subcategory"]
                st.session_state["form_conf"] = ai_s["confidence"]
                st.session_state["form_reason"] = ai_s["explanation"]
                st.session_state["form_status"] = "completed"
                st.session_state["decision_mode"] = "copied_ai_suggestion_for_review"
                st.rerun()

    # --- Human Decision Form ---
    st.markdown("##### ✍️ Your Human Decision (Sole Human Reviewer)")
    primary_options = ["scam", "legitimate", "uncertain"]
    chosen_primary = st.radio(
        "Primary label",
        options=primary_options,
        horizontal=True,
        format_func=lambda x: {"scam": "scam (1)", "legitimate": "legitimate (0)", "uncertain": "uncertain (null)"}[x],
        key="form_primary",
    )

    if chosen_primary:
        sub_opts = valid_subcategories_for(chosen_primary, taxonomy)
        if chosen_primary == "uncertain" and "" not in sub_opts:
            sub_opts = sub_opts + [""]
        cur_sub = st.session_state.get("form_subcat", "")
        if cur_sub not in sub_opts:
            st.session_state["form_subcat"] = sub_opts[0]
        chosen_sub = st.selectbox(
            f"Subcategory (valid options for '{chosen_primary}')",
            options=sub_opts,
            key="form_subcat",
        )
    else:
        chosen_sub = ""
        st.caption("Select a primary label above to choose a matching subcategory.")

    conf_opts = ["high", "medium", "low"]
    chosen_conf = st.radio(
        "Evidence confidence",
        options=conf_opts,
        horizontal=True,
        key="form_conf",
    )

    chosen_reason = st.text_area(
        "Evidence-based reason (cite observable cues from the anonymized text)",
        key="form_reason",
        height=85,
        placeholder="e.g., One-way OTP notice with do-not-share warning; or: Masked shortlink without sender header — insufficient evidence.",
    )

    status_opts = ["completed", "pending", "needs_adjudication", "skipped_unclear"]
    if st.session_state.get("form_status") not in status_opts:
        st.session_state["form_status"] = "completed"
    chosen_status = st.selectbox("Review status to save", options=status_opts, key="form_status")

    # Navigation & Save buttons
    b1, b2, b3, b4, b5 = st.columns([1.1, 1.5, 1.7, 1.1, 1.1])

    def _do_save(advance_pending: bool) -> None:
        errs = validate_human_decision(
            reviewer_id=reviewer_id,
            primary_label=chosen_primary or "",
            subcategory=chosen_sub or "",
            reason=chosen_reason or "",
            evidence_confidence=chosen_conf or "",
            review_status=chosen_status,
            taxonomy=taxonomy,
        )
        if errs:
            for e in errs:
                st.error(e)
            return

        rec["reviewer_id"] = reviewer_id.strip() if chosen_status != "pending" else ""
        rec["primary_label"] = (chosen_primary or "") if chosen_status != "pending" else ""
        rec["subcategory"] = (chosen_sub or "") if chosen_status != "pending" else ""
        rec["reason"] = (chosen_reason or "").strip() if chosen_status != "pending" else ""
        rec["evidence_confidence"] = (chosen_conf or "") if chosen_status != "pending" else ""
        rec["review_status"] = chosen_status

        save_human_decisions_csv(rows, COMPLETED_CSV)
        if chosen_status != "pending":
            mode = st.session_state.get("decision_mode", "manual")
            if mode == "copied_ai_suggestion_for_review":
                if (chosen_primary == ai_s["suggested_primary_label"]
                    and chosen_sub == ai_s["suggested_subcategory"]
                    and chosen_reason.strip() == ai_s["explanation"].strip()):
                    final_mode = "approved_ai_suggestion"
                else:
                    final_mode = "edited_ai_suggestion"
            else:
                final_mode = "manual"
            append_human_audit_event(
                AUDIT_LOG_JSONL,
                source_record_id=rid,
                reviewer_id=rec["reviewer_id"],
                primary_label=rec["primary_label"],
                subcategory=rec["subcategory"],
                evidence_confidence=rec["evidence_confidence"],
                review_status=rec["review_status"],
                decision_mode=final_mode,
                ai_suggested_label=ai_s["suggested_primary_label"],
            )

        if advance_pending:
            nxt = next((i for i in range(cur_idx + 1, len(rows)) if rows[i]["review_status"] == "pending"), None)
            if nxt is None:
                nxt = next((i for i in range(len(rows)) if rows[i]["review_status"] == "pending"), None)
            if nxt is not None:
                st.session_state["current_idx"] = nxt
                st.session_state["flash_msg"] = ("success", f"Saved {rid} ({chosen_status}). Moved to next pending record.")
            else:
                st.session_state["flash_msg"] = ("success", f"Saved {rid}. All 780 records reviewed!")
        else:
            st.session_state["flash_msg"] = ("success", f"Saved {rid} ({chosen_status}) to reviewer_a_annotation_completed.csv.")

        st.session_state["loaded_rid"] = None
        st.rerun()

    if b1.button("← Previous", use_container_width=True, disabled=(pos_in_filtered == 0)):
        st.session_state["current_idx"] = filtered_indices[pos_in_filtered - 1]
        st.session_state["loaded_rid"] = None
        st.rerun()

    if b2.button("Save Decision", use_container_width=True):
        _do_save(advance_pending=False)

    if b3.button("Save & Next Pending →", type="primary", use_container_width=True):
        _do_save(advance_pending=True)

    if b4.button("Next →", use_container_width=True, disabled=(pos_in_filtered >= len(filtered_indices) - 1)):
        st.session_state["current_idx"] = filtered_indices[pos_in_filtered + 1]
        st.session_state["loaded_rid"] = None
        st.rerun()

    if b5.button("Reset to Pending", use_container_width=True):
        rec["reviewer_id"] = ""
        rec["primary_label"] = ""
        rec["subcategory"] = ""
        rec["reason"] = ""
        rec["evidence_confidence"] = ""
        rec["review_status"] = "pending"
        save_human_decisions_csv(rows, COMPLETED_CSV)
        st.session_state["loaded_rid"] = None
        st.session_state["flash_msg"] = ("warning", f"Reset {rid} back to pending.")
        st.rerun()

    with st.expander("Quick Policy & Taxonomy Reminder"):
        st.markdown(
            "- **Do NOT** auto-label all promotions or raw spam as `scam` or `legitimate`.\n"
            "- **Stock-tip / WhatsApp investing-group messages alone** are NOT proof of fraud — use `uncertain` unless explicit guaranteed return, deposit/unlock fee, or credential theft appears.\n"
            "- **One-way OTPs (`do not share`) & government/regulator warnings (`CERT-In`, `RBI`, `UIDAI`, `DoT`, `TRAI`)** are `legitimate`.\n"
            "- **Masked URLs (`<URL_SHORT>`, `<URL_HTTP>`) & missing sender headers:** if domain authenticity decides the label, choose `uncertain`."
        )


if __name__ == "__main__":
    main()
