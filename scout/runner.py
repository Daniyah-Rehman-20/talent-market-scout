"""A thin session wrapper used by the CLI and the web UI: start, see the pause, resume."""
import uuid
from dataclasses import dataclass
from typing import Any, Optional

from langgraph.types import Command

from .graph import build_graph
from .models import HiringRequest, MarketBrief, Settings


@dataclass
class Step:
    kind: str                      # "clarify" | "plan_review" | "done"
    payload: dict
    brief: Optional[MarketBrief] = None
    markdown: str = ""


class ScoutSession:
    def __init__(self, graph=None):
        self.graph = graph
        self.config = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 100}

    def start(self, request: HiringRequest, settings: Optional[Settings] = None) -> Step:
        if self.graph is None:
            self.graph = build_graph(rules_only=bool(settings and settings.rules_only),
                                     local_llm=bool(settings and settings.local_llm))
        return self._advance({"request": request, "settings": settings or Settings()})

    def resume(self, value: Any) -> Step:
        # Empty dictionaries can be interpreted as an empty map of interrupt IDs.
        return self._advance(Command(resume=True if value == {} else value))

    def _advance(self, graph_input) -> Step:
        self.graph.invoke(graph_input, self.config)
        snap = self.graph.get_state(self.config)
        if snap.next:                                   # paused at an interrupt()
            payload = snap.tasks[0].interrupts[0].value
            return Step(kind=payload["type"], payload=payload)
        return Step(kind="done", payload={}, brief=snap.values["brief"],
                    markdown=snap.values["brief_markdown"])
