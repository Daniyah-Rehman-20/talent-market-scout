"""Explicit non-LLM mode for live Adzuna searches."""
import re

from langchain_core.messages import AIMessage

from . import config, skills
from .models import BatchResult, BriefDraft, PostingFacts, SearchPlan

ROLE = "Which specific job title should I search for?"
CITY = "Which city or metro area should I use?"
COUNTRY = "Which Adzuna country code should I use (for example, in or us)?"


def assess_request(state):
    req = state["request"]
    answers = {x.question: x.answer for x in state.get("clarifications", [])}
    role = answers.get(ROLE, req.role)
    city = answers.get(CITY, req.location)
    country = answers.get(COUNTRY, req.country or "").lower()
    if not country:
        if re.search(r"\b(bangalore|bengaluru|india|mumbai|delhi|hyderabad)\b", city, re.I):
            country = "in"
        elif re.search(r"\b(texas|tx|houston|usa|us|austin|dallas)\b", city, re.I):
            country = "us"
    questions = []
    if role.lower() in {"engineer", "analyst", "manager", "developer", "designer"}:
        questions.append(ROLE)
    if city.lower() in {"texas", "california", "india", "usa", "us"}:
        questions.append(CITY)
    if country not in config.ADZUNA_COUNTRIES:
        questions.append(COUNTRY)
    if state["clarify_rounds"] >= config.MAX_CLARIFY_ROUNDS:
        if COUNTRY in questions:
            raise ValueError("A supported Adzuna country code is required.")
        questions = []
    return {"request": req.model_copy(update=dict(role=role, location=city, country=country)),
            "pending_questions": questions,
            "assumptions": ["Adzuna search using title words and a fixed skill dictionary. No LLM used."]}


def plan_search(state):
    req = state["request"]
    plan = SearchPlan(title_variants=[req.role], where=req.location, country=req.country,
                      target_postings=state["settings"].target_postings)
    return {"plan": plan}


def fetch_agent(state):
    plan = state["plan"]
    page = state.get("fetch_rounds", 0) + 1
    calls = []
    if (page - 1) * 50 < plan.target_postings and len(state.get("postings", [])) < plan.target_postings:
        for i, title in enumerate(plan.title_variants[:config.MAX_TOOL_CALLS_PER_ROUND]):
            calls.append(dict(name="search_jobs", id=f"r{state['broaden_count']}p{page}t{i}",
                              args=dict(what=title, where=plan.where, country=plan.country,
                                        page=page, max_days_old=plan.max_days_old)))
    return {"fetch_messages": [AIMessage(content="", tool_calls=calls)], "fetch_rounds": page}


def broaden_search(state):
    plan = state["plan"]
    days = min(plan.max_days_old + 30, 180)
    return {"plan": plan.model_copy(update={"max_days_old": days}),
            "broaden_count": state["broaden_count"] + 1, "fetch_rounds": 0,
            "search_log": [f"Expanded the search window to {days} days."]}


TERMS = set(skills.ALIASES) - {"net", "node", "ts", "js", "ml"}
TERMS.update(["Java", "Docker", "Spark", "Snowflake", "Scala", "C++", "Angular", "Linux",
              "Databricks", "Kafka", "Git", "Spring Boot", "ETL", "REST", "Terraform"])
PATTERNS = [(t, re.compile(r"(?<!\w)" + re.escape(t) + r"(?!\w)", re.I)) for t in sorted(TERMS)]


def analyse_batch(payload):
    facts = []
    for p in payload["batch"]:
        text = p.title + " " + p.description
        matches = [t for t, regex in PATTERNS if regex.search(text)]
        facts.append(PostingFacts(id=p.id, is_relevant=True, skills=matches))
    result = BatchResult(batch_index=payload["batch_index"], posting_ids=[f.id for f in facts],
                         facts=facts)
    return {"batch_results": [result]}


def draft(state):
    s, req = state["stats"], state["request"]
    top = s.skills.top
    recent = s.demand.share_last_7d
    findings = [dict(statement=f"{s.n_relevant} of {s.n_fetched} unique ads matched the title words.",
                     dimension="demand"),
                dict(statement=f"{s.pay.n_with_pay} ads had usable pay. " +
                     ("Ask for a budget before suggesting a range." if s.pay.n_with_pay < 5
                      else "Check seniority before using the middle half as a range."), dimension="salary")]
    if top:
        findings.append(dict(statement=f"{top[0].name} appeared in {top[0].postings} matching ads.",
                             dimension="skills"))
    return BriefDraft(summary=f"Adzuna returned {s.n_relevant} title matches for {req.role} in {req.location}.",
                      insights=findings, suggested_title=req.role, lead_skills=[k.name for k in top[:5]],
                      outlook="Competitive" if s.n_relevant >= 15 else "Favourable",
                      outlook_reason=f"Using 15 competing listings as a rough threshold. " +
                      (f"{recent:.0%} of dated matches were posted in the past week. " if recent is not None else "") +
                      "Applicant supply is unknown.")
