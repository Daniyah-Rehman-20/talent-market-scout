"""Test local inference boundaries without downloading weights in CI."""
from langchain_core.messages import AIMessage
import pytest

from scout import local
from scout.models import HiringRequest, Posting, Settings
from scout.runner import ScoutSession


class BoundModel:
    def bind_tools(self, tools, tool_choice):
        assert tools == [local.search_jobs]
        assert tool_choice == "required"
        return self

    def invoke(self, messages):
        return AIMessage(content="", tool_calls=[dict(
            name="search_jobs", id="call1",
            args={"country": "gb", "where": "London", "what": "Invalid", "page": 20})])


@pytest.mark.parametrize("role,city", [("Data Analyst", "Bangalore"), ("Engineer", "Texas")])
def test_local_graph(world, monkeypatch, role, city):
    answers = {
        local.Scope: local.Scope(job="specific", place="city", country="us"),
        local.PlanChoice: local.PlanChoice(days=30, related_title="Other"),
        local.Extraction: local.Extraction(skills=["Imaginary Tool"]),
        local.Advice: local.Advice(outlook="Competitive", priority="pay"),
    }
    monkeypatch.setattr(local, "ask", lambda schema, *_: answers[schema])
    monkeypatch.setattr(local, "chat", lambda: BoundModel())
    session = ScoutSession()
    step = session.start(HiringRequest(role=role, location=city), Settings(local_llm=True))
    if city == "Texas":
        assert step.kind == "clarify" and not world.queries
        step = session.resume(["Software Engineer", "Houston, TX"])
        expected = ("Software Engineer", "Houston, TX", "us")
    else:
        expected = (role, city, "in")
    assert step.kind == "done"
    assert world.queries == [expected, expected]
    assert step.brief.stats.n_analysed == 100
    assert "Imaginary Tool" not in step.markdown
    assert "Qwen called search_jobs" in step.markdown


def test_filter_skill_candidates():
    req = HiringRequest(role="Data Analyst", location="Bangalore")
    p = Posting(id="1", title="Data Analyst", company="Example", location="Bangalore",
                description="Excel and Tableau")
    assert local.skill_candidates(["Example", "Data Analyst", "Tableau", "Bangalore"], req, [p]) == {"Tableau"}


def test_retry_bad_json(monkeypatch):
    class Model:
        values = iter(["not JSON", '{"skills":["SQL"]}'])

        def bind(self, **kwargs):
            return self

        def invoke(self, messages):
            return AIMessage(content=next(self.values))

    monkeypatch.setattr(local, "chat", Model)
    assert local.ask(local.Extraction, "Extract", ["SQL"]).skills == ["SQL"]
