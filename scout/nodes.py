"""Graph nodes and routing functions."""
import json
import logging
from typing import TypedDict

from langchain_core.messages import (AIMessage, HumanMessage, RemoveMessage, SystemMessage,
                                     ToolMessage)
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.types import Send, interrupt

from . import analysis, config, confidence, llm, prompts
from .models import (QA, BatchAnalysis, BatchResult, BriefDraft, HiringRequest, Insight, MarketBrief,
                     MarketStats, Posting, Recommendations, RequestAssessment, RunNotes, SalaryBand,
                     SearchPlan, Settings)
from .render import render_markdown
from .state import ScoutState
from .tools import search_jobs

log = logging.getLogger("scout.nodes")


# =====================  1. intake  =====================
def intake(state: ScoutState) -> dict:
    """Normalise the caller's request and set defaults. No LLM here: it is plain validation."""
    req = state["request"]
    req = req.model_copy(update={"role": req.role.strip(), "location": req.location.strip()})
    return {"request": req, "settings": state.get("settings") or Settings(),
            "clarify_rounds": 0, "broaden_count": 0, "search_attempts": 0}


# =====================  2. clarify  =====================
def assess_request(state: ScoutState) -> dict:
    req: HiringRequest = state["request"]
    qa = state.get("clarifications", [])
    rounds = state.get("clarify_rounds", 0)
    final_round = rounds >= config.MAX_CLARIFY_ROUNDS

    text = f"Request: {req.model_dump_json(exclude_none=True)}\n"
    if qa:
        text += "Clarifications so far:\n" + "\n".join(f"Q: {x.question}\nA: {x.answer}" for x in qa)
    if final_round:
        text += "\nNo more questions are allowed. Resolve everything with best guesses and list them as assumptions."

    try:
        a = llm.structured(RequestAssessment, [SystemMessage(prompts.ASSESS), HumanMessage(text)])
    except llm.LLMFailure as exc:
        from .rules import assess_request as assess_by_rules
        result = assess_by_rules(state)
        result["assumptions"] = ["Model triage failed. Used rules to resolve the request."]
        result["warnings"] = [str(exc)]
        return result

    country = (a.country or "").lower() or None
    country = country if country in config.ADZUNA_COUNTRIES else None
    questions = [q.strip() for q in a.questions if q.strip()][:3]
    assumptions = list(a.assumptions)
    clear = a.is_clear and not questions

    if country is None and not final_round and not any("country" in q.lower() for q in questions):
        questions.append("Which country is this role in?")
        clear = False
    if final_round:
        questions, clear = [], True
        if country is None:
            country = "us"
            assumptions.append("Country could not be determined; searched the US.")

    new_req = req.model_copy(update={"role": a.role or req.role, "location": a.location or req.location,
                                     "country": country, "seniority": a.seniority or req.seniority,
                                     "work_mode": a.work_mode or req.work_mode})
    return {"request": new_req, "pending_questions": [] if clear else questions, "assumptions": assumptions}


def route_clarity(state: ScoutState) -> str:
    """Decision 1: ask the user, or go straight to planning."""
    return "ask_user" if state.get("pending_questions") else "plan_search"


def _as_answers(raw, questions: list[str]) -> list[str]:
    """Accept a string, a list aligned with the questions, or a {question: answer} dict."""
    if isinstance(raw, dict):
        out = [str(raw.get(q, "")) for q in questions]
    elif isinstance(raw, (list, tuple)):
        out = [str(x) for x in raw]
    else:
        out = [str(raw)]
    out += [""] * (len(questions) - len(out))
    return [a.strip() or "(no answer given)" for a in out[: len(questions)]]


def ask_user(state: ScoutState) -> dict:
    """HUMAN-IN-THE-LOOP pause. interrupt() saves state to the checkpointer and stops the graph.
    On Command(resume=...) LangGraph re-runs this node from the top, and interrupt() returns the
    resume value. Nothing with side effects may sit above the interrupt() call."""
    questions = state["pending_questions"]
    raw = interrupt({"type": "clarify", "questions": questions})
    answers = _as_answers(raw, questions)
    return {"clarifications": [QA(question=q, answer=a) for q, a in zip(questions, answers)],
            "clarify_rounds": state.get("clarify_rounds", 0) + 1, "pending_questions": []}


# =====================  3. plan and gather  =====================
def _fallback_plan(req: HiringRequest, target: int) -> SearchPlan:
    return SearchPlan(title_variants=[req.role], where=req.location, country=req.country or "us",
                      target_postings=target, min_relevant=config.MIN_RELEVANT,
                      rationale="Fallback plan: exact title, location as given.")


def plan_search(state: ScoutState) -> dict:
    req, target = state["request"], state["settings"].target_postings
    text = f"Request: {req.model_dump_json(exclude_none=True)}\nTarget postings: {target}"
    try:
        plan = llm.structured(SearchPlan, [SystemMessage(prompts.PLAN), HumanMessage(text)])
        warn = []
    except llm.LLMFailure as exc:
        plan, warn = _fallback_plan(req, target), [f"Planner failed, used a fallback plan ({exc})"]
    plan = plan.model_copy(update={"country": req.country or plan.country, "target_postings": target,
                                   "min_relevant": config.MIN_RELEVANT})
    if not plan.title_variants:
        plan = plan.model_copy(update={"title_variants": [req.role]})
    return {"plan": plan, "warnings": warn, "fetch_messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES)]}


def route_review(state: ScoutState) -> str:
    return "review_plan" if state["settings"].require_plan_approval else "fetch_agent"


def review_plan(state: ScoutState) -> dict:
    """Optional second pause: user approves the plan or sends edits as a dict of plan fields."""
    plan = state["plan"]
    decision = interrupt({"type": "plan_review", "plan": plan.model_dump()})
    if isinstance(decision, dict) and decision:
        allowed = {k: v for k, v in decision.items()
                   if k in {"title_variants", "where", "max_days_old", "target_postings"}}
        try:
            edited = SearchPlan.model_validate({**plan.model_dump(), **allowed})
            if not edited.title_variants or any(not t.strip() for t in edited.title_variants):
                raise ValueError("At least one title is required")
            return {"plan": edited, "search_log": [f"User edited the plan: {sorted(allowed)}"]}
        except Exception:
            return {"warnings": ["Plan edits were invalid and ignored."]}
    return {}


def _plan_prompt(plan: SearchPlan, have: int) -> str:
    return (f"Plan: {plan.model_dump_json()}\nUnique postings so far: {have}. "
            f"Target: {plan.target_postings}. Start fetching.")


def _default_calls(plan: SearchPlan) -> list[dict]:
    return [{"name": "search_jobs", "id": f"fallback-{i}", "type": "tool_call",
             "args": {"what": v, "where": plan.where, "country": plan.country,
                      "max_days_old": plan.max_days_old, "page": 1, "results_per_page": 50}}
            for i, v in enumerate(plan.title_variants[:3])]


def fetch_agent(state: ScoutState) -> dict:
    """The model decides which searches to run. Tool results come back as compact summaries."""
    plan, msgs = state["plan"], state.get("fetch_messages", [])
    new: list = []
    if not msgs:
        new = [SystemMessage(prompts.FETCH_SYSTEM),
               HumanMessage(_plan_prompt(plan, len(state.get("postings", []))))]
    try:
        reply = llm.tool_model([search_jobs]).invoke(list(msgs) + new)
    except Exception as exc:
        reply = AIMessage(content="model unavailable")
        new_warn = [f"Fetch model call failed ({type(exc).__name__}); used default searches."]
    else:
        new_warn = []
    rounds = state.get("fetch_rounds", 0) + 1
    # Guard: if the model fetched nothing on its first turn, run the plan's default searches ourselves.
    if rounds == 1 and not getattr(reply, "tool_calls", None):
        reply = AIMessage(content="Running the plan's default searches.", tool_calls=_default_calls(plan))
        new_warn = new_warn or ["Model made no tool calls on its first turn; used default searches."]
    return {"fetch_messages": new + [reply], "fetch_rounds": rounds, "warnings": new_warn}


def route_fetch(state: ScoutState) -> str:
    last = state["fetch_messages"][-1]
    allowed = min(max(config.MAX_TOOL_ROUNDS, -(-state["plan"].target_postings // 50) + 1), 12)
    if getattr(last, "tool_calls", None) and state.get("fetch_rounds", 0) <= allowed:
        return "run_tools"
    return "assess_postings"


def run_tools(state: ScoutState) -> dict:
    """Execute the model's tool calls. Full postings go into state; the model only sees a summary,
    so the context window never fills with postings."""
    plan = state["plan"]
    seen = {p.dedupe_key() for p in state.get("postings", [])}
    seen_ids = {p.id for p in state.get("postings", [])}
    new_postings, replies, errors, dups = [], [], [], 0

    for call in state["fetch_messages"][-1].tool_calls[: config.MAX_TOOL_CALLS_PER_ROUND]:
        args = {**call["args"], "country": plan.country}       # the model may not change the country
        raw = search_jobs.invoke(args)
        data = json.loads(raw)
        if not data.get("ok"):
            errors.append(data["error"])
            replies.append(ToolMessage(content=raw, tool_call_id=call["id"]))
            continue
        batch_new = 0
        for item in data["postings"]:
            p = Posting.model_validate(item)
            key = p.dedupe_key()
            if p.id in seen_ids or key in seen:
                dups += 1
                continue
            seen.add(key), seen_ids.add(p.id)
            new_postings.append(p)
            batch_new += 1
        total = len(state.get("postings", [])) + len(new_postings)
        summary = {"ok": True, "returned": len(data["postings"]), "new_unique": batch_new,
                   "total_unique_so_far": total, "target": plan.target_postings,
                   "sample_titles": [x["title"] for x in data["postings"][:4]]}
        replies.append(ToolMessage(content=json.dumps(summary), tool_call_id=call["id"]))
    return {"fetch_messages": replies, "postings": new_postings, "duplicates_removed": dups,
            "api_errors": errors}


def assess_postings(state: ScoutState) -> dict:
    rel = analysis.relevant_postings(state.get("postings", []), state["plan"])
    return {"relevant_count": len(rel), "search_attempts": state.get("search_attempts", 0) + 1}


def route_enough(state: ScoutState):
    """Decision 2: enough relevant postings? If not, broaden (at most twice); otherwise fan out
    one parallel analysis task per batch with Send."""
    plan = state["plan"]
    if state["relevant_count"] < plan.min_relevant and state.get("broaden_count", 0) < config.MAX_BROADEN:
        return "broaden_search"
    batches = analysis.make_batches(state.get("postings", []), plan)
    if state["settings"].local_llm:
        batches = [b[i:i+20] for b in batches for i in range(0, len(b), 20)]
    if not batches:
        return "aggregate"
    return [Send("analyse_batch", {"batch": b, "batch_index": i, "request": state["request"]})
            for i, b in enumerate(batches)]


def broaden_search(state: ScoutState) -> dict:
    n = state.get("broaden_count", 0) + 1
    old, req = state["plan"], state["request"]
    text = (f"Retry number {n}.\nRequest: {req.model_dump_json(exclude_none=True)}\n"
            f"Previous plan: {old.model_dump_json()}\nRelevant postings found: {state['relevant_count']}")
    try:
        new = llm.structured(SearchPlan, [SystemMessage(prompts.BROADEN), HumanMessage(text)])
        new = new.model_copy(update={"country": old.country, "target_postings": old.target_postings,
                                     "min_relevant": old.min_relevant})
    except llm.LLMFailure:
        new = old.model_copy(update={"max_days_old": min(old.max_days_old * 2, 90),
                                     "rationale": "Fallback: widened the date window only."})
    new = new.model_copy(update={"max_days_old": max(new.max_days_old, old.max_days_old)})
    log_line = (f"Broadened (retry {n}): window {old.max_days_old} to {new.max_days_old} days; "
                f"titles {new.title_variants}; location '{new.where or 'country-wide'}'. {new.rationale}")
    return {"plan": new, "broaden_count": n, "fetch_rounds": 0, "search_log": [log_line],
            "fetch_messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES)]}


# =====================  4. analyse  =====================
class BatchInput(TypedDict):
    batch: list[Posting]
    batch_index: int
    request: HiringRequest


def analyse_batch(payload: BatchInput) -> dict:
    """Runs once per batch, in parallel. Returns per-posting facts; counting happens later in code."""
    batch, idx = payload["batch"], payload["batch_index"]
    rows = [{"id": p.id, "title": p.title, "company": p.company,
             "description": p.description[: config.DESC_CHARS]} for p in batch]
    text = (f"Target role: {payload['request'].role} in {payload['request'].location}\n"
            f"Postings (JSON):\n{json.dumps(rows)}")
    ids = [p.id for p in batch]
    try:
        out = llm.structured(BatchAnalysis, [SystemMessage(prompts.ANALYSE), HumanMessage(text)])
        valid = [f for f in out.facts if f.id in set(ids)]
        res = BatchResult(batch_index=idx, posting_ids=ids, facts=valid)
    except llm.LLMFailure as exc:
        res = BatchResult(batch_index=idx, posting_ids=ids, error=str(exc))
    return {"batch_results": [res]}


def aggregate(state: ScoutState) -> dict:
    stats = analysis.compute_stats(state.get("postings", []), state.get("batch_results", []),
                                   state["plan"], state["request"])
    return {"stats": stats}


# =====================  5. brief  =====================
def _basis(stats: MarketStats, dimension: str) -> tuple[int, str]:
    """n postings behind a finding, and the confidence tag for it."""
    cov = stats.analysis_coverage
    if dimension == "salary":
        n = stats.pay.n_with_pay
        spread = ((stats.pay.p75 - stats.pay.p25) / stats.pay.median) if stats.pay.median else None
        return n, confidence.tag(n, spread=spread, coverage=cov)
    if dimension == "skills":
        n = stats.skills.n_postings_with_skills
        return n, confidence.tag(n, coverage=cov)
    return stats.n_relevant, confidence.tag(stats.n_relevant)


def _salary_band(stats: MarketStats):
    p = stats.pay
    if p.n_with_pay >= config.MIN_PAY_N_FOR_BAND and p.p25 is not None:
        return SalaryBand(low=p.p25, high=p.p75, currency=p.currency)
    return None


def _template_draft(state: ScoutState) -> BriefDraft:
    """Used when the LLM cannot produce a valid brief. Numbers only, no judgement."""
    s, req = state["stats"], state["request"]
    skills = [k.name for k in s.skills.top[:5]]
    ins = [{"statement": f"{s.n_relevant} relevant postings were found for {req.role} in {req.location}.",
            "dimension": "demand"}]
    if s.pay.median is not None:
        ins.append({"statement": f"Median stated pay is {s.pay.currency} {s.pay.median:,.0f} per year.",
                    "dimension": "salary"})
    if skills:
        ins.append({"statement": "Most requested skills: " + ", ".join(skills) + ".", "dimension": "skills"})
    return BriefDraft(summary=f"{s.n_relevant} relevant postings for {req.role} in {req.location}. "
                              "The narrative could not be generated; figures below are computed directly.",
                      insights=ins, suggested_title=req.role, lead_skills=skills,
                      outlook="Competitive",
                      outlook_reason="Default value: the language model failed, so no market call was made.")


def write_brief(state: ScoutState) -> dict:
    stats, req = state["stats"], state["request"]
    warnings = list(state.get("warnings", []))
    notes = RunNotes(
        questions_and_answers=state.get("clarifications", []), postings_fetched=stats.n_fetched,
        postings_analysed=stats.n_analysed, duplicates_removed=state.get("duplicates_removed", 0),
        search_attempts=state.get("search_attempts", 0), search_log=state.get("search_log", []),
        assumptions=list(state.get("assumptions", [])), warnings=warnings)

    for e in sorted(set(state.get("api_errors", []))):
        notes.warnings.append(f"Jobs API: {e}")
    failed = [r for r in state.get("batch_results", []) if r.error]
    if failed:
        notes.warnings.append(f"{len(failed)} analysis batch(es) failed; skills and pay from description are "
                              "undercounted.")
    if req.currency and stats.pay.currency and req.currency.upper() != stats.pay.currency:
        notes.warnings.append(f"Pay is reported in {stats.pay.currency}; no currency conversion to "
                              f"{req.currency.upper()} was applied.")
    plan = state["plan"]
    if stats.n_relevant < plan.min_relevant:
        notes.warnings.append(f"Only {stats.n_relevant} relevant postings after "
                              f"{state.get('broaden_count', 0)} broadening attempt(s); treat findings as directional.")
    if stats.pay.n_converted:
        notes.warnings.append(f"{stats.pay.n_converted} pay figure(s) looked hourly or monthly and were "
                              "converted to annual.")

    if stats.n_relevant == 0:
        brief = MarketBrief(role=req.role, location=req.location, status="insufficient_data",
                            summary=f"No relevant postings were found for {req.role} in {req.location}, "
                                    "so no market call can be made.", stats=stats, run_notes=notes)
    else:
        payload = {"request": req.model_dump(exclude_none=True),
                   "clarifications": [q.model_dump() for q in state.get("clarifications", [])],
                   "assumptions": notes.assumptions, "stats": stats.model_dump()}
        try:
            from . import local, rules
            if state["settings"].local_llm:
                draft = local.draft(state)
            elif state["settings"].rules_only:
                draft = rules.draft(state)
            else:
                draft = llm.structured(BriefDraft, [SystemMessage(prompts.BRIEF),
                                                HumanMessage(json.dumps(payload, default=str))])
        except llm.LLMFailure as exc:
            notes.warnings.append(f"Brief writer failed; template brief used and outlook is a placeholder ({exc}).")
            draft = _template_draft(state)

        allowed = {k.name.lower(): k.name for k in stats.skills.top}
        lead = [allowed[s.lower()] for s in draft.lead_skills if s.lower() in allowed]
        lead = lead or [k.name for k in stats.skills.top[:5]]
        insights = []
        for d in draft.insights:
            n, conf = _basis(stats, d.dimension)
            insights.append(Insight(statement=d.statement, dimension=d.dimension, confidence=conf, n_postings=n))
        brief = MarketBrief(
            role=req.role, location=req.location, summary=draft.summary, insights=insights,
            recommendations=Recommendations(suggested_title=draft.suggested_title,
                                            salary_band=_salary_band(stats), lead_skills=lead),
            outlook=draft.outlook, outlook_reason=draft.outlook_reason, stats=stats, run_notes=notes)
    return {"brief": brief, "brief_markdown": render_markdown(brief)}
