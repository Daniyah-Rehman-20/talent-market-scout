"""Minimal Streamlit UI. Run with: streamlit run app.py
It handles both pauses: the clarifying questions and the optional plan review."""
import json
import os

from scout import config

import streamlit as st

from scout.models import HiringRequest, Settings
from scout.runner import ScoutSession

st.set_page_config(page_title="Talent Market Scout", layout="centered")
st.title("Talent Market Scout")
st.caption("Search live Adzuna listings and compare skills, employers and disclosed pay.")

ss = st.session_state
ss.setdefault("session", None)
ss.setdefault("step", None)

if ss.session is None:
    def example(role, location):
        ss.role, ss.location = role, location

    left, right = st.columns(2)
    left.button("Data Analyst · Bangalore", on_click=example, args=("Data Analyst", "Bangalore"))
    right.button("Engineer · Texas", on_click=example, args=("Engineer", "Texas"))
    provider = config.MODEL.partition(":")[0]
    key = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY",
           "google_genai": "GOOGLE_API_KEY"}.get(provider)
    if key and not os.getenv(key, "").strip():
        rules = True
        st.info("Rules mode is active. Live Adzuna search works without a model key.")
    else:
        rules = st.radio("Analysis", ["Rules · no model key", "LLM · configured provider"],
                         horizontal=True).startswith("Rules")
    with st.form("request"):
        role = st.text_input("Role", key="role")
        location = st.text_input("Location", key="location")
        c1, c2 = st.columns(2)
        seniority = c1.text_input("Seniority (LLM only)", disabled=rules)
        currency = c2.text_input("Currency (optional)", placeholder="INR")
        approve = st.checkbox("Let me review the search plan before fetching")
        go = st.form_submit_button("Start", type="primary")
    if go and not (role.strip() and location.strip()):
        st.warning("Enter both a role and a location.")
    elif go:
        ss.session = ScoutSession()
        req = HiringRequest(role=role, location=location, seniority=seniority or None, currency=currency or None)
        with st.spinner("Working..."):
            ss.step = ss.session.start(req, Settings(require_plan_approval=approve, rules_only=rules))
        st.rerun()
else:
    step = ss.step
    if step.kind == "clarify":
        st.subheader("A few questions first")
        with st.form("clarify"):
            answers = [st.text_input(q, key=f"q{i}") for i, q in enumerate(step.payload["questions"])]
            sent = st.form_submit_button("Continue")
        if sent and not all(a.strip() for a in answers):
            st.warning("Please answer each question.")
        elif sent:
            with st.spinner("Resuming..."):
                try:
                    ss.step = ss.session.resume(answers)
                except ValueError:
                    ss.session = ss.step = None
                    st.error("Please start again with a supported country code.")
                    st.stop()
            st.rerun()
    elif step.kind == "plan_review":
        st.subheader("Review the search plan")
        st.json(step.payload["plan"])
        edits = st.text_area("Optional JSON edits (title_variants, where, max_days_old, target_postings)", "{}")
        if st.button("Approve and fetch"):
            try:
                value = json.loads(edits or "{}")
            except json.JSONDecodeError:
                st.error("Edits are not valid JSON.")
                st.stop()
            with st.spinner("Fetching and analysing..."):
                ss.step = ss.session.resume(value)
            st.rerun()
    else:
        stats = step.brief.stats
        if not stats.n_fetched:
            warnings = step.brief.run_notes.warnings
            errors = [w for w in warnings if w.startswith("Jobs API:")]
            if errors:
                st.error("The search failed. " + " ".join(errors))
            elif any("triage" in w.lower() or "planner failed" in w.lower() for w in warnings):
                st.warning("The model could not plan this search. Retry in rules mode.")
            else:
                st.warning("Adzuna returned no listings for this search. Check the title and city.")
            if st.button("Start over", type="primary"):
                ss.session = ss.step = None
                st.rerun()
            st.stop()
        a, b, c = st.columns(3)
        a.metric("Unique ads", stats.n_fetched)
        b.metric("Relevant ads", stats.n_relevant)
        c.metric("Usable salaries", stats.pay.n_with_pay)
        st.markdown(step.markdown)
        st.download_button("Download questions.json", json.dumps(
            [q.model_dump() for q in step.brief.run_notes.questions_and_answers], indent=2),
            "questions.json")
        st.download_button("Download brief.json", step.brief.model_dump_json(indent=2), "brief.json")
        st.download_button("Download brief.md", step.markdown, "brief.md")
    if st.button("Start over"):
        ss.session = ss.step = None
        st.rerun()
