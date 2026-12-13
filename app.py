"""Minimal Streamlit UI. Run with: streamlit run app.py
It handles both pauses: the clarifying questions and the optional plan review."""
import json
import os

from scout import config, local

import streamlit as st

from scout.models import HiringRequest, Settings
from scout.runner import ScoutSession

st.set_page_config(page_title="Talent Market Scout", layout="centered")
st.title("Talent Market Scout")
st.caption("Search live Adzuna listings and compare skills, employers and disclosed pay.")

ss = st.session_state
ss.setdefault("session", None)
ss.setdefault("step", None)

def advance(action, *args):
    try:
        return action(*args)
    except Exception as exc:
        ss.session = ss.step = None
        st.error(f"Search interrupted ({type(exc).__name__}). Check the model server and try again.")
        if st.button("Return to search"):
            st.rerun()
        st.stop()


if ss.session is None:
    def example(role, location):
        ss.role, ss.location = role, location

    left, right = st.columns(2)
    left.button("Data Analyst · Bangalore", on_click=example, args=("Data Analyst", "Bangalore"))
    right.button("Engineer · Texas", on_click=example, args=("Engineer", "Texas"))
    provider = config.MODEL.partition(":")[0]
    key = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY",
           "google_genai": "GOOGLE_API_KEY"}.get(provider)
    modes = ["Local Qwen3"] if local.ready() else []
    if not key or os.getenv(key, "").strip():
        modes.append("Configured provider")
    modes.append("Rules only")
    mode = st.radio("Analysis", modes, horizontal=True)
    rules = mode == "Rules only"
    use_local = mode == "Local Qwen3"
    if use_local:
        st.caption("Qwen runs on this computer. A live search can take a few minutes.")
    elif len(modes) == 1:
        st.info("No model connected. Run the local server to enable Qwen.")
    with st.form("request"):
        role = st.text_input("Role", key="role")
        location = st.text_input("Location", key="location")
        c1, c2 = st.columns(2)
        seniority = c1.text_input("Seniority (optional)", disabled=rules)
        work_mode = st.selectbox("Work mode", ["Any", "Remote", "On-site", "Hybrid"], disabled=rules)
        currency = c2.text_input("Currency (optional)", placeholder="INR")
        approve = st.checkbox("Let me review the search plan before fetching")
        go = st.form_submit_button("Start", type="primary")
    if go and not (role.strip() and location.strip()):
        st.warning("Enter both a role and a location.")
    elif go:
        ss.session = ScoutSession()
        req = HiringRequest(role=role, location=location, seniority=seniority or None, work_mode=None if work_mode == "Any" else work_mode, currency=currency or None)
        with st.spinner("Checking the request and searching Adzuna..."):
            ss.step = advance(ss.session.start, req, Settings(require_plan_approval=approve, rules_only=rules, local_llm=use_local))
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
                ss.step = advance(ss.session.resume, answers)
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
                ss.step = advance(ss.session.resume, value)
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
            "questions.json", on_click="ignore")
        st.download_button("Download brief.json", step.brief.model_dump_json(indent=2), "brief.json", on_click="ignore")
        st.download_button("Download brief.md", step.markdown, "brief.md", on_click="ignore")
    if st.button("Start over"):
        ss.session = ss.step = None
        st.rerun()
