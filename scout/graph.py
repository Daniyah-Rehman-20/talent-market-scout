"""Graph wiring. Read this file first: it is the whole control flow in one place."""
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from . import nodes
from .state import ScoutState


def build_graph(checkpointer=None, *, rules_only=False, local_llm=False):
    from . import local, rules
    engine = local if local_llm else rules if rules_only else nodes
    g = StateGraph(ScoutState)
    for name in ("intake", "assess_request", "ask_user", "plan_search", "review_plan", "fetch_agent",
                 "run_tools", "assess_postings", "broaden_search", "aggregate", "write_brief"):
        g.add_node(name, getattr(engine, name, getattr(nodes, name)))
    g.add_node("analyse_batch", engine.analyse_batch)

    g.add_edge(START, "intake")
    g.add_edge("intake", "assess_request")
    # Decision 1: clarify or skip
    g.add_conditional_edges("assess_request", nodes.route_clarity, ["ask_user", "plan_search"])
    g.add_edge("ask_user", "assess_request")          # loop: re-assess with the answers
    # Optional second pause: approve the plan
    g.add_conditional_edges("plan_search", nodes.route_review, ["review_plan", "fetch_agent"])
    g.add_edge("review_plan", "fetch_agent")
    # Tool-calling loop
    g.add_conditional_edges("fetch_agent", nodes.route_fetch, ["run_tools", "assess_postings"])
    g.add_edge("run_tools", "fetch_agent")
    # Decision 2: enough postings, or broaden; otherwise fan out batches in parallel
    g.add_conditional_edges("assess_postings", nodes.route_enough,
                            ["broaden_search", "analyse_batch", "aggregate"])
    g.add_edge("broaden_search", "fetch_agent")
    g.add_edge("analyse_batch", "aggregate")          # runs once, after every batch finishes
    g.add_edge("aggregate", "write_brief")
    g.add_edge("write_brief", END)

    return g.compile(checkpointer=checkpointer or MemorySaver())
