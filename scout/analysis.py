"""Deterministic aggregation. The LLM extracts facts per posting; this module counts them."""
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Optional

from . import config
from .models import (BatchResult, DemandStats, EmployerCount, HiringRequest, MarketStats,
                     PayStats, Posting, PostingFacts, SearchPlan, SkillCount, SkillStats)
from .salary import posting_pay, quartiles, trim_outliers
from .skills import count_skills

_TOKEN = re.compile(r"[a-z0-9+#.]+")
_STOP = {"and", "or", "the", "of", "a", "an", "for", "in", "at", "to", "-", "/"}


def _tokens(text: str) -> set[str]:
    return {t for t in _TOKEN.findall(text.lower()) if t not in _STOP}


def is_title_match(posting: Posting, plan: SearchPlan) -> bool:
    """Cheap relevance test: every token of some title variant appears in the posting title."""
    title = _tokens(posting.title)
    return any(v and _tokens(v) <= title for v in plan.title_variants)


def relevant_postings(postings: list[Posting], plan: SearchPlan) -> list[Posting]:
    return [p for p in postings if is_title_match(p, plan)]


def make_batches(postings: list[Posting], plan: SearchPlan) -> list[list[Posting]]:
    rel = relevant_postings(postings, plan)
    rel.sort(key=lambda p: p.created or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    rel = rel[: config.MAX_ANALYSED]
    return [rel[i:i + config.BATCH_SIZE] for i in range(0, len(rel), config.BATCH_SIZE)]


def compute_stats(postings: list[Posting], results: list[BatchResult], plan: SearchPlan,
                  request: HiringRequest, now: Optional[datetime] = None) -> MarketStats:
    now = now or datetime.now(timezone.utc)
    facts: dict[str, PostingFacts] = {f.id: f for r in results for f in r.facts}
    attempted = [i for r in results for i in r.posting_ids]
    by_id = {p.id: p for p in postings}

    # A posting is relevant if the LLM said so; if the LLM never saw it, fall back to the title match.
    rel = []
    for p in relevant_postings(postings, plan):
        f = facts.get(p.id)
        if f is None or f.is_relevant:     # no LLM facts (failed or omitted): keep on the title match
            rel.append(p)
    analysed = [p for p in rel if p.id in facts]
    coverage = len(facts) / len(attempted) if attempted else 1.0
    n = len(rel)

    # --- demand ---
    ages = sorted(a for a in (p.age_days(now) for p in rel) if a is not None)
    demand = DemandStats()
    if ages:
        demand.median_age_days = round(ages[len(ages) // 2], 1)
        demand.share_last_7d = round(sum(a <= 7 for a in ages) / len(ages), 2)
        demand.share_last_30d = round(sum(a <= 30 for a in ages) / len(ages), 2)
    names = {}
    employers = Counter()
    for p in rel:
        key = "".join(p.company.casefold().split()) if p.company else ""
        if key:
            names.setdefault(key, p.company)
            employers[names[key]] += 1
    demand.top_employers = [EmployerCount(name=k, postings=v) for k, v in employers.most_common(5)]

    # --- pay ---
    country = request.country or plan.country
    currency = config.ADZUNA_COUNTRIES.get(country, "")
    values, converted, from_desc = [], 0, 0
    for p in rel:
        f = facts.get(p.id)
        annual, conv, desc = posting_pay(p, f.stated_salary if f else None, country)
        if annual is not None:
            values.append(annual)
            converted += conv
            from_desc += desc
    kept, dropped = trim_outliers(values)
    pay = PayStats(currency=currency, n_with_pay=len(kept), n_converted=converted,
                   n_outliers_dropped=dropped, n_from_description=from_desc,
                   disclosure_share=round(len(kept) / n, 2) if n else 0.0)
    if kept:
        q1, med, q3 = quartiles(kept)
        pay.p25, pay.median, pay.p75 = round(q1), round(med), round(q3)

    # --- skills ---
    skill_lists = [facts[p.id].skills for p in analysed]
    top = count_skills(skill_lists)
    denom = len(skill_lists) or 1
    skills = SkillStats(n_postings_with_skills=len(skill_lists),
                        top=[SkillCount(name=k, postings=v, share=round(v / denom, 2)) for k, v in top])

    return MarketStats(n_fetched=len(postings), n_relevant=n, n_analysed=len(analysed),
                       analysis_coverage=round(coverage, 2), demand=demand, pay=pay, skills=skills)
