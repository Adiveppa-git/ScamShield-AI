"""Blind Dual-Reviewer Streamlit Interface (Milestone 13 Task 13.1).

Launch from repository root:
    streamlit run backend/datasets/processed/message_v3/category_dataset/annotation_system/app.py

Requires hashed reviewer credentials via environment variable
`SCAMSHIELD_ANNOTATION_CREDS_JSON` (path to JSON array created by
`storage.make_credential_record`). Zero secrets are hardcoded in this file.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from storage import (  # noqa: E402
    AnnotationError,
    AnnotationStore,
    AuthorizationError,
    DEFAULT_CREDENTIALS_ENV,
    DuplicateSubmissionError,
    ExportRefusedError,
    PILOT_OVERLAP_TARGET,
    RELEASE_OVERLAP_TARGET,
    ReviewerIndependenceError,
    ReviewerSession,
    TARGET_KAPPA,
)

st.set_page_config(page_title="ScamShield AI — Annotation System", layout="wide")


@st.cache_resource
def get_store() -> AnnotationStore:
    return AnnotationStore()


def _render_login(store: AnnotationStore) -> None:
    st.title("ScamShield AI — Human Annotation System")
    st.info(
        f"Authorized reviewers only. Configure hashed credentials via `{DEFAULT_CREDENTIALS_ENV}`. "
        "Reviewers see blind sanitized text only — no legacy spam/ham labels, no partner decisions, "
        "and no automated category guesses."
    )
    with st.form("login_form"):
        slot = st.selectbox("Review Role / Slot", ["REVIEWER_A", "REVIEWER_B", "ADJUDICATOR"])
        reviewer_id = st.text_input("Reviewer ID")
        passcode = st.text_input("Access Passcode", type="password")
        submitted = st.form_submit_button("Sign In")
    if submitted:
        try:
            session = store.authenticate_reviewer(slot, reviewer_id, passcode)
            st.session_state["session"] = session
            st.rerun()
        except AuthorizationError as exc:
            st.error(str(exc))


def _render_reviewer_workspace(store: AnnotationStore, session: ReviewerSession) -> None:
    categories = list(store.taxonomy.training_classes) + list(store.taxonomy.review_only_states)
    scam_classes = list(store.taxonomy.scam_classes)
    conf_levels = list(store.confidence_levels)

    rec = store.get_next_record(session)
    if rec is None:
        st.success("No pending records remain for your role.")
        return

    st.subheader(f"Record `{rec['record_id']}` · Template Group `{rec['group_key']}`")
    st.caption(f"Language: `{rec['language_tag']}` · Source: `{rec['source_dataset']}`")
    st.text_area("Sanitized Message (do NOT visit URLs)", value=rec["sanitized_message"], height=160, disabled=True)

    if session.slot == "ADJUDICATOR":
        st.warning(f"Status: `{rec['status']}` — Reviewer identities are hidden.")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Anonymous Slot A**")
            st.json(rec["slot_a_decision"] or {"status": "no submission"})
        with c2:
            st.markdown("**Anonymous Slot B**")
            st.json(rec["slot_b_decision"] or {"status": "no submission"})

    with st.form(f"review_form_{rec['record_id']}"):
        primary = st.selectbox("Primary Category (Taxonomy v2)", [""] + categories)
        secondary_list = st.multiselect(
            "Optional Secondary Scam Categories (multi-intent only)",
            options=scam_classes,
        )
        confidence = st.selectbox("Confidence", conf_levels, index=0)
        reason = st.text_area("Evidence / Reason (required for submit or flag)")

        col1, col2, col3 = st.columns(3)
        btn_submit = col1.form_submit_button("Submit Annotation", type="primary")
        btn_skip = col2.form_submit_button("Skip")
        btn_flag = col3.form_submit_button("Flag for Adjudication") if session.slot != "ADJUDICATOR" else False

    try:
        if btn_submit:
            if session.slot == "ADJUDICATOR":
                new_status = store.submit_adjudication(
                    session,
                    rec["record_id"],
                    primary_category=primary,
                    secondary_category=",".join(secondary_list),
                    confidence=confidence,
                    evidence_reason=reason,
                )
            else:
                new_status = store.submit_review(
                    session,
                    rec["record_id"],
                    action="submit",
                    primary_category=primary,
                    secondary_category=",".join(secondary_list),
                    confidence=confidence,
                    evidence_reason=reason,
                )
            st.success(f"Saved `{rec['record_id']}` → status `{new_status}`.")
            st.rerun()
        elif btn_skip and session.slot != "ADJUDICATOR":
            new_status = store.submit_review(session, rec["record_id"], action="skip", evidence_reason=reason)
            st.info(f"Skipped `{rec['record_id']}` → status `{new_status}`.")
            st.rerun()
        elif btn_flag and session.slot != "ADJUDICATOR":
            new_status = store.submit_review(
                session,
                rec["record_id"],
                action="flag_adjudication",
                evidence_reason=reason,
            )
            st.warning(f"Flagged `{rec['record_id']}` → status `{new_status}`.")
            st.rerun()
    except (AnnotationError, AuthorizationError, DuplicateSubmissionError, ReviewerIndependenceError) as exc:
        st.error(str(exc))


def _render_quality_monitor(store: AnnotationStore) -> None:
    st.subheader("Quality Monitoring & Training Export Gate")
    metrics = store.compute_quality_metrics()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Queue", metrics["total_queue_records"])
    c2.metric("Dual Overlap", metrics["dual_reviewed_overlap_count"])
    c3.metric("Agreed / Disagreed", f"{metrics['agreement_count']} / {metrics['disagreement_count']}")
    c4.metric(
        "Cohen's κ",
        f"{metrics['cohens_kappa']:.3f}" if metrics["cohens_kappa"] is not None else "Insufficient overlap",
    )
    st.caption(
        f"Pilot target: {PILOT_OVERLAP_TARGET} overlapping · Release target: {RELEASE_OVERLAP_TARGET} overlapping · "
        f"Target κ >= {TARGET_KAPPA}"
    )

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Status Counts**")
        st.json(metrics["status_counts"])
        st.markdown("**Reviewer Slot Workload (anonymized)**")
        st.json(metrics["reviewer_slot_workload"])
    with col_b:
        st.markdown("**Approved Per-Category Counts (10 Training Classes)**")
        st.json(metrics["per_category_approved_counts"])

    st.divider()
    if st.button("Export Approved Training Dataset (Fail-Closed)"):
        try:
            res = store.export_training_dataset()
            st.success(f"Exported {res['exported_rows']} approved rows to `{res['output_path']}`.")
        except ExportRefusedError as exc:
            st.error(f"Export refused (gates not met): {exc}")


def main() -> None:
    store = get_store()
    session: ReviewerSession | None = st.session_state.get("session")
    if session is None:
        _render_login(store)
        return

    st.sidebar.markdown(f"**Active Slot:** `{session.slot}`")
    if st.sidebar.button("Sign Out"):
        st.session_state.pop("session", None)
        st.rerun()

    tab_review, tab_monitor = st.tabs(["Annotation Workspace", "Quality Monitor"])
    with tab_review:
        _render_reviewer_workspace(store, session)
    with tab_monitor:
        _render_quality_monitor(store)


if __name__ == "__main__":
    main()
