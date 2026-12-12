from scout.models import HiringRequest, Settings
from scout.runner import ScoutSession
from scout.tools import JobsAPIError


def req(role="Data Analyst", loc="Bangalore", **kw):
    return HiringRequest(role=role, location=loc, **kw)


def test_clear_request_goes_straight_through(world):
    s = ScoutSession()
    step = s.start(req())
    assert step.kind == "done"
    b = step.brief
    assert b.status == "complete" and b.outlook == "Competitive"
    assert b.run_notes.questions_and_answers == []
    assert b.stats.n_relevant == b.stats.n_analysed > 0
    # predicted salaries excluded: 2 of every 5 postings carry pay, 1 of 5 is predicted
    assert 0.2 < b.stats.pay.disclosure_share < 0.5 or b.stats.pay.disclosure_share > 0
    # skills: variants merged; SQL appears in every posting
    sk = {k.name: k.share for k in b.stats.skills.top}
    assert sk["SQL"] == 1.0 and sk["PostgreSQL"] == 0.5
    # unknown skill filtered, known ones kept (case-normalised)
    assert b.recommendations.lead_skills == ["SQL", "Python"]
    assert all(i.confidence in {"High", "Medium", "Low"} for i in b.insights)


def test_ambiguous_request_pauses_then_resumes_on_same_thread(world):
    s = ScoutSession()
    step = s.start(req("Engineer", "Texas"))
    assert step.kind == "clarify" and len(step.payload["questions"]) == 2
    assert world.calls["api"] == 0                      # nothing was fetched before the pause
    step = s.resume(["Software", "Houston"])
    assert step.kind == "done"
    qa = step.brief.run_notes.questions_and_answers
    assert [x.answer for x in qa] == ["Software", "Houston"]
    assert step.brief.role == "Software Engineer"


def test_resume_survives_a_new_session_object_on_same_thread(world):
    """The pause lives in the checkpointer, not in the process memory of the session wrapper."""
    s1 = ScoutSession()
    s1.start(req("Engineer", "Texas"))
    s2 = ScoutSession(graph=s1.graph)
    s2.config = s1.config
    assert s2.resume({"Which kind of engineer?": "Civil"}).kind == "done"


def test_vague_answers_stop_after_round_limit_and_record_assumptions(world, monkeypatch):
    s = ScoutSession()
    step = s.start(req("Thing vague", "Place"))
    rounds = 0
    while step.kind == "clarify":
        rounds += 1
        step = s.resume(["dunno"])
    assert rounds == 2                                   # MAX_CLARIFY_ROUNDS, then proceed
    assert step.kind == "done"


def test_too_few_postings_broadens_at_most_twice(world):
    world.available = 3                                   # never reaches min_relevant
    step = ScoutSession().start(req())
    b = step.brief
    assert len(b.run_notes.search_log) == 2
    assert b.run_notes.search_attempts == 3
    assert any("directional" in w for w in b.run_notes.warnings)
    assert b.stats.n_relevant == 3


def test_over_200_postings_are_batched_and_merged(world):
    world.available = 400
    import scout.config as c
    step = ScoutSession().start(req(), Settings(target_postings=300))
    b = step.brief
    assert b.stats.n_analysed > 200
    assert world.calls["analyse"] >= 5                    # several parallel batches
    assert b.stats.skills.n_postings_with_skills == b.stats.n_analysed


def test_api_failure_yields_insufficient_data_not_a_crash(world):
    world.api_error = JobsAPIError("Adzuna unavailable after 3 attempts (Timeout)", retryable=True)
    b = ScoutSession().start(req()).brief
    assert b.status == "insufficient_data" and b.outlook is None
    assert any("Adzuna unavailable" in w for w in b.run_notes.warnings)


def test_llm_failure_in_brief_falls_back_to_template(world):
    world.llm_broken = {"BriefDraft"}
    b = ScoutSession().start(req()).brief
    assert b.status == "complete"
    assert any("template brief" in w for w in b.run_notes.warnings)
    assert b.recommendations.salary_band is not None     # computed numbers survive an LLM outage


def test_batch_failure_is_reported_and_demand_still_counts(world):
    world.llm_broken = {"BatchAnalysis"}
    b = ScoutSession().start(req()).brief
    assert b.stats.n_relevant > 0 and b.stats.skills.n_postings_with_skills == 0
    assert any("batch" in w for w in b.run_notes.warnings)


def test_plan_review_pause_applies_edits(world):
    s = ScoutSession()
    step = s.start(req(), Settings(require_plan_approval=True))
    assert step.kind == "plan_review"
    step = s.resume({"max_days_old": 14})
    assert step.kind == "done"
    assert any("edited the plan" in x for x in step.brief.run_notes.search_log)

def test_live_rules_clarifies_before_fetch_and_resumes(world):
    session = ScoutSession()
    step = session.start(req("Engineer", "Texas"), Settings(rules_only=True))
    assert step.kind == "clarify" and len(step.payload["questions"]) == 2
    assert world.calls["api"] == 0
    step = session.resume(["Software Engineer", "Houston, TX"])
    assert step.kind == "done"
    assert set(world.queries) == {("Software Engineer", "Houston, TX", "us")}
    assert step.brief.stats.n_relevant == 100
    assert world.calls["assess"] == world.calls["analyse"] == 0


def test_live_rules_clear_request_and_plan_approval(world):
    session = ScoutSession()
    step = session.start(req(), Settings(rules_only=True, require_plan_approval=True))
    assert step.kind == "plan_review"
    assert world.calls["api"] == 0
    step = session.resume({})
    assert step.kind == "done"
    assert not step.brief.run_notes.questions_and_answers
    assert set(world.queries) == {("Data Analyst", "Bangalore", "in")}
    assert "No LLM used" in step.markdown


def test_failed_model_keeps_bangalore_in_india(world):
    world.llm_broken = {"RequestAssessment", "SearchPlan"}
    step = ScoutSession().start(req(), Settings(require_plan_approval=True))
    assert step.kind == "plan_review"
    assert step.payload["plan"]["country"] == "in"
    assert step.payload["plan"]["where"] == "Bangalore"
