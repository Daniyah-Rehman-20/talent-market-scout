"""Pydantic models: graph-state building blocks, LLM output schemas, and the final brief."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field


# ---------- request and clarification ----------
class HiringRequest(BaseModel):
    role: str
    location: str
    seniority: Optional[str] = None
    work_mode: Optional[str] = None      # remote / onsite / hybrid
    currency: Optional[str] = None
    country: Optional[str] = None        # Adzuna two-letter code, resolved during intake


class Settings(BaseModel):
    rules_only: bool = False
    local_llm: bool = False
    require_plan_approval: bool = False
    target_postings: int = 100


class QA(BaseModel):
    question: str
    answer: str


class RequestAssessment(BaseModel):
    """LLM verdict on whether the request is specific enough to search."""
    is_clear: bool = Field(description="True if a search can start without asking anything")
    questions: list[str] = Field(default_factory=list, description="1-3 targeted questions, empty if clear")
    role: str = Field(description="Best resolved job title")
    location: str = Field(description="Best resolved location, as specific as the user made it")
    country: Optional[str] = Field(default=None, description="Two-letter country code, lowercase")
    seniority: Optional[str] = None
    work_mode: Optional[str] = None
    assumptions: list[str] = Field(default_factory=list, description="Guesses made to resolve vague input")


# ---------- search plan ----------
class SearchPlan(BaseModel):
    title_variants: list[str] = Field(description="1-5 job title variants to search")
    where: str = Field(description="Location string for the jobs API; empty string for country-wide")
    country: str = Field(description="Two-letter Adzuna country code")
    max_days_old: int = Field(default=30, ge=1, le=180)
    target_postings: int = Field(default=100, ge=10, le=600)
    min_relevant: int = Field(default=15, ge=1)
    rationale: str = Field(default="", description="One sentence on why this plan")


# ---------- postings ----------
class Posting(BaseModel):
    id: str
    title: str
    company: str = ""
    location: str = ""
    description: str = ""
    created: Optional[datetime] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_predicted: bool = False       # Adzuna's own estimate, not an employer-stated figure
    contract_time: Optional[str] = None
    url: Optional[str] = None

    def age_days(self, now: Optional[datetime] = None) -> Optional[float]:
        if not self.created:
            return None
        now = now or datetime.now(timezone.utc)
        created = self.created if self.created.tzinfo else self.created.replace(tzinfo=timezone.utc)
        return max((now - created).total_seconds() / 86400, 0.0)

    def dedupe_key(self) -> str:
        norm = lambda s: " ".join((s or "").lower().split())
        return f"{norm(self.company)}|{norm(self.title)}|{norm(self.location)}"


# ---------- per-batch LLM analysis ----------
class StatedSalary(BaseModel):
    min: Optional[float] = None
    max: Optional[float] = None
    period: Literal["hourly", "daily", "weekly", "monthly", "annual"] = "annual"


class PostingFacts(BaseModel):
    id: str
    is_relevant: bool = Field(description="False if the posting is not really this role")
    skills: list[str] = Field(default_factory=list, description="Up to 12 concrete skills, tools or certifications")
    stated_salary: Optional[StatedSalary] = Field(
        default=None, description="Pay explicitly written in the description text, if any")


class BatchAnalysis(BaseModel):
    facts: list[PostingFacts]


class BatchResult(BaseModel):
    batch_index: int
    posting_ids: list[str]
    facts: list[PostingFacts] = Field(default_factory=list)
    error: Optional[str] = None


# ---------- computed market statistics (deterministic, not LLM) ----------
class EmployerCount(BaseModel):
    name: str
    postings: int


class DemandStats(BaseModel):
    median_age_days: Optional[float] = None
    share_last_7d: Optional[float] = None
    share_last_30d: Optional[float] = None
    top_employers: list[EmployerCount] = Field(default_factory=list)


class PayStats(BaseModel):
    currency: str = ""
    period: str = "annual"
    n_with_pay: int = 0
    disclosure_share: float = 0.0
    median: Optional[float] = None
    p25: Optional[float] = None
    p75: Optional[float] = None
    n_converted: int = 0         # values rescaled from hourly/monthly to annual
    n_outliers_dropped: int = 0
    n_from_description: int = 0  # pay read from description text by the LLM


class SkillCount(BaseModel):
    name: str
    postings: int
    share: float


class SkillStats(BaseModel):
    n_postings_with_skills: int = 0
    top: list[SkillCount] = Field(default_factory=list)


class MarketStats(BaseModel):
    n_fetched: int = 0
    n_relevant: int = 0
    n_analysed: int = 0
    analysis_coverage: float = 1.0
    demand: DemandStats = Field(default_factory=DemandStats)
    pay: PayStats = Field(default_factory=PayStats)
    skills: SkillStats = Field(default_factory=SkillStats)


# ---------- brief ----------
Confidence = Literal["High", "Medium", "Low"]
Dimension = Literal["demand", "recency", "employers", "salary", "pay_transparency", "skills"]
Outlook = Literal["Favourable", "Competitive", "Hard to fill"]


class DraftInsight(BaseModel):
    statement: str
    dimension: Dimension = Field(description="Which computed statistic this finding rests on")


class BriefDraft(BaseModel):
    """What the LLM writes. Numbers, confidence and the salary band are filled in by code."""
    summary: str = Field(description="2-3 sentences on the market for this role and location")
    insights: list[DraftInsight] = Field(description="3-6 findings, each tied to one dimension")
    suggested_title: str
    lead_skills: list[str] = Field(description="Skills to lead the job description with, from the supplied list")
    outlook: Outlook
    outlook_reason: str = Field(description="One line")


class Insight(BaseModel):
    statement: str
    dimension: Dimension
    confidence: Confidence
    n_postings: int


class SalaryBand(BaseModel):
    low: float
    high: float
    currency: str
    period: str = "annual"
    basis: str = "middle 50% of postings that state pay"


class Recommendations(BaseModel):
    suggested_title: str
    salary_band: Optional[SalaryBand] = None
    lead_skills: list[str] = Field(default_factory=list)


class RunNotes(BaseModel):
    questions_and_answers: list[QA] = Field(default_factory=list)
    postings_fetched: int = 0
    postings_analysed: int = 0
    duplicates_removed: int = 0
    search_attempts: int = 0
    search_log: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class MarketBrief(BaseModel):
    role: str
    location: str
    status: Literal["complete", "insufficient_data"] = "complete"
    summary: str
    insights: list[Insight] = Field(default_factory=list)
    recommendations: Optional[Recommendations] = None
    outlook: Optional[Outlook] = None            # None only when status is insufficient_data
    outlook_reason: str = ""
    stats: MarketStats = Field(default_factory=MarketStats)
    run_notes: RunNotes = Field(default_factory=RunNotes)
