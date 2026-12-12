"""Fakes for the LLM and the jobs API so the graph logic can be tested offline."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from scout import llm, tools
from scout.models import (BatchAnalysis, BriefDraft, DraftInsight, Posting, PostingFacts,
                          RequestAssessment, SearchPlan)


class World:
    """Mutable knobs a test can turn."""
    available = 120          # postings the fake API has per title query
    api_error = None         # set to a JobsAPIError to make every call fail
    llm_broken = set()       # schema names that should raise LLMFailure
    calls = {"api": 0, "assess": 0, "analyse": 0}


@pytest.fixture
def world(monkeypatch):
    w = World()
    w.llm_broken, w.calls = set(), {"api": 0, "assess": 0, "analyse": 0}

    w.queries = []
    w.query = {"what": "Data Analyst", "where": "Bangalore", "country": "in"}

    def fake_api(what, where, country, max_days_old=30, page=1, results_per_page=50, attempts=3):
        w.calls["api"] += 1
        w.queries.append((what, where, country))
        if w.api_error:
            raise w.api_error
        start = (page - 1) * results_per_page
        n = max(0, min(results_per_page, w.available - start))
        now = datetime.now(timezone.utc)
        out = []
        for i in range(start, start + n):
            has_pay = i % 5 < 2
            out.append(Posting(
                id=f"{what}-{i}", title=what.title(), company=f"Company {i % 37}", location=f"{where or 'Anywhere'} area {i % 11}",
                description=f"Looking for a {what}", created=now - timedelta(days=i % 28),
                salary_min=80_000 + (i % 7) * 5_000 if has_pay else None,
                salary_max=100_000 + (i % 7) * 5_000 if has_pay else None,
                salary_predicted=(i % 5 == 3)))   # predicted pay must be ignored
        return out

    def fake_structured(schema, messages, attempts=2):
        text = messages[-1].content
        if schema.__name__ in w.llm_broken:
            raise llm.LLMFailure(f"{schema.__name__} broken")
        if schema is RequestAssessment:
            w.calls["assess"] += 1
            if "vague" in text:   # keeps asking, to test the round limit
                return RequestAssessment(is_clear=False, role="Thing vague", location="Place", country="us",
                                         questions=["Can you be more specific?"])
            if "Texas" in text and "Clarifications so far" not in text and "No more questions" not in text:
                return RequestAssessment(is_clear=False, role="Engineer", location="Texas", country="us",
                                         questions=["Which kind of engineer?", "Whole state or one city?"])
            if "Clarifications so far" in text:
                return RequestAssessment(is_clear=True, role="Software Engineer", location="Houston, TX",
                                         country="us")
            if "vague" in text:   # keeps asking, to test the round limit
                return RequestAssessment(is_clear=False, role="Thing vague", location="Place", country="us",
                                         questions=["Can you be more specific?"])
            return RequestAssessment(is_clear=True, role="Data Analyst", location="Bangalore", country="in")
        if schema is SearchPlan:
            if "Houston" in text:
                w.query = {"what": "Software Engineer", "where": "Houston, TX", "country": "us"}
                return SearchPlan(title_variants=["Software Engineer"], where="Houston, TX",
                                  country="us", max_days_old=30)
            if "Retry number" in text:
                return SearchPlan(title_variants=["Data Analyst", "Business Analyst"], where="", country="in",
                                  max_days_old=60, rationale="Added an adjacent title.")
            return SearchPlan(title_variants=["Data Analyst"], where="Bangalore", country="in", max_days_old=30)
        if schema is BatchAnalysis:
            w.calls["analyse"] += 1
            rows = json.loads(text.split("Postings (JSON):\n")[1])
            facts = []
            for k, r in enumerate(rows):
                skills = ["Postgres", "PostgreSQL", "SQL"] if k % 2 == 0 else ["Python", "sql"]
                facts.append(PostingFacts(id=r["id"], is_relevant=True, skills=skills))
            return BatchAnalysis(facts=facts)
        if schema is BriefDraft:
            return BriefDraft(
                summary="Steady demand.", suggested_title=w.query["what"], lead_skills=["sql", "Python", "Nonexistent"],
                insights=[DraftInsight(statement="Demand is steady.", dimension="demand"),
                          DraftInsight(statement="Pay is disclosed in a minority of ads.", dimension="salary"),
                          DraftInsight(statement="SQL leads.", dimension="skills")],
                outlook="Competitive", outlook_reason="Demand-side read: many employers, moderate freshness.")
        raise AssertionError(schema)

    class FakeToolModel:
        def invoke(self, messages):
            if any(isinstance(m, ToolMessage) for m in messages):
                # keep paging until the summary says the target was reached
                last = [m for m in messages if isinstance(m, ToolMessage)][-1]
                total = json.loads(last.content).get("total_unique_so_far", 0) if last.content.startswith("{\"ok\": true") else 0
                target = int(__import__('re').search(r'Target: (\d+)', messages[1].content).group(1))
                pages = sum(1 for m in messages if isinstance(m, AIMessage) and m.tool_calls)
                if total < target and pages < 12 and json.loads(last.content).get("new_unique", 0) > 0:
                    return AIMessage(content="more", tool_calls=[{
                        "name": "search_jobs", "id": f"p{pages}", "type": "tool_call",
                        "args": {**w.query, "page": pages + 1}}])
                return AIMessage(content="done")
            return AIMessage(content="", tool_calls=[{
                "name": "search_jobs", "id": "c0", "type": "tool_call",
                "args": {**w.query, "page": 1}}])

    monkeypatch.setattr(tools, "adzuna_search", fake_api)
    monkeypatch.setattr(llm, "structured", fake_structured)
    monkeypatch.setattr(llm, "tool_model", lambda t: FakeToolModel())
    return w
