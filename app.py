"""Minimal Streamlit UI. Run with: streamlit run app.py
It handles both pauses: the clarifying questions and the optional plan review."""
import json

import streamlit as st

from scout.models import HiringRequest, Settings
from scout.runner import ScoutSession

st.set_page_config(page_title="Talent Market Scout", layout="centered")
st.title("Talent Market Scout")

ss = st.session_state
ss.setdefault("session", None)
ss.setdefault("step", None)

if ss.session is None:
    with st.form("request"):
        role = st.text_input("Role", placeholder="Data Analyst")
        location = st.text_input("Location", placeholder="Bangalore")
        c1, c2 = st.columns(2)
        seniority = c1.text_input("Seniority (optional)")
        currency = c2.text_input("Currency (optional)", placeholder="INR")
        approve = st.checkbox("Let me review the search plan before fetching")
        go = st.form_submit_button("Start")
    if go and role and location:
        ss.session = ScoutSession()
        req = HiringRequest(role=role, location=location, seniority=seniority or None, currency=currency or None)
        with st.spinner("Working..."):
            ss.step = ss.session.start(req, Settings(require_plan_approval=approve))
        st.rerun()
else:
    step = ss.step
    if step.kind == "clarify":
        st.subheader("A few questions first")
        with st.form("clarify"):
            answers = [st.text_input(q, key=f"q{i}") for i, q in enumerate(step.payload["questions"])]
            sent = st.form_submit_button("Continue")
        if sent:
            with st.spinner("Resuming..."):
                ss.step = ss.session.resume(answers)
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
        st.markdown(step.markdown)
        st.download_button("Download brief.json", step.brief.model_dump_json(indent=2), "brief.json")
        st.download_button("Download brief.md", step.markdown, "brief.md")
    if st.button("Start over"):
        ss.session = ss.step = None
        st.rerun()
