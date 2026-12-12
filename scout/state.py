"""The graph state. Every field says who writes it and how concurrent writes merge."""
import operator
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from .models import (QA, BatchResult, HiringRequest, MarketBrief, MarketStats, Posting,
                     SearchPlan, Settings)


class ScoutState(TypedDict, total=False):
    # --- input (caller) ---
    request: HiringRequest                    # intake and assess_request refine it
    settings: Settings

    # --- clarification loop ---
    clarifications: Annotated[list[QA], operator.add]   # appended by ask_user, one QA per question
    pending_questions: list[str]              # set by assess_request, cleared by ask_user
    clarify_rounds: int                       # pauses used so far
    assumptions: list[str]                    # replaced on each assessment (latest list wins)

    # --- search and fetch ---
    plan: SearchPlan                          # plan_search, review_plan, broaden_search
    fetch_messages: Annotated[list[AnyMessage], add_messages]  # tool-calling transcript for one attempt
    fetch_rounds: int                         # model<->tool loops in the current attempt
    postings: Annotated[list[Posting], operator.add]    # unique postings; run_tools dedupes before appending
    duplicates_removed: Annotated[int, operator.add]
    api_errors: Annotated[list[str], operator.add]
    search_attempts: int
    broaden_count: int
    relevant_count: int                       # title-match count, drives the "enough postings?" decision
    search_log: Annotated[list[str], operator.add]

    # --- analysis ---
    batch_results: Annotated[list[BatchResult], operator.add]  # one entry per parallel batch
    stats: MarketStats                        # aggregate

    # --- output ---
    brief: MarketBrief
    brief_markdown: str
    warnings: Annotated[list[str], operator.add]
