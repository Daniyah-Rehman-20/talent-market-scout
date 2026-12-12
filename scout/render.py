"""Markdown rendering of the brief."""
from .models import MarketBrief


def _money(v, cur):
    return f"{cur} {v:,.0f}" if v is not None else "n/a"


def render_markdown(b: MarketBrief) -> str:
    out = [f"# Market brief: {b.role}, {b.location}", ""]
    if b.status == "insufficient_data":
        out += ["Status: insufficient data. No outlook was given.", ""]
    out += ["## Summary", "", b.summary, ""]

    if b.insights:
        out += ["## Insights", ""]
        for i in b.insights:
            out.append(f"- [{i.confidence}, {i.n_postings} postings] {i.statement}")
        out.append("")

    if b.recommendations:
        r = b.recommendations
        out += ["## Recommendations", "", f"- Suggested title: {r.suggested_title}"]
        if r.salary_band:
            s = r.salary_band
            out.append(f"- Salary band: {_money(s.low, s.currency)} to {_money(s.high, s.currency)} per year "
                       f"({s.basis})")
        else:
            out.append("- Salary band: not enough postings with stated pay to recommend one")
        if r.lead_skills:
            out.append(f"- Lead the job description with: {', '.join(r.lead_skills)}")
        out.append("")

    if b.outlook:
        out += ["## Hiring outlook", "", f"{b.outlook}. {b.outlook_reason}", ""]

    s = b.stats
    out += ["## Key numbers", "",
            f"- Relevant postings: {s.n_relevant} of {s.n_fetched} fetched",
            f"- Postings with stated pay: {s.pay.n_with_pay} ({s.pay.disclosure_share:.0%})"]
    if s.pay.median is not None:
        out.append(f"- Pay (annual, {s.pay.currency}): median {s.pay.median:,.0f}, "
                   f"middle 50% {s.pay.p25:,.0f} to {s.pay.p75:,.0f}")
    if s.demand.top_employers:
        out.append("- Top employers: " + ", ".join(f"{e.name} ({e.postings})" for e in s.demand.top_employers))
    if s.skills.top:
        out.append("- Most requested skills: " + ", ".join(
            f"{k.name} ({k.share:.0%})" for k in s.skills.top[:8]))
    out.append("")

    n = b.run_notes
    out += ["## Run notes", ""]
    if n.questions_and_answers:
        out.append("Questions asked:")
        out += [f"- Q: {qa.question}\n  A: {qa.answer}" for qa in n.questions_and_answers]
    else:
        out.append("No clarifying questions were needed.")
    out += ["", f"- Postings fetched: {n.postings_fetched} ({n.duplicates_removed} duplicates removed), "
                f"analysed: {n.postings_analysed}",
            f"- Search attempts: {n.search_attempts}"]
    out += [f"- Search change: {x}" for x in n.search_log]
    out += [f"- Assumption: {x}" for x in n.assumptions]
    out += [f"- Warning: {x}" for x in n.warnings]
    return "\n".join(out) + "\n"
