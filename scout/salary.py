"""Pay normalisation: one currency (the country's), one period (annual)."""
import statistics
from typing import Optional

from .models import Posting, StatedSalary

HOURS_PER_YEAR = 2080
PERIOD_FACTOR = {"hourly": HOURS_PER_YEAR, "daily": 260, "weekly": 52, "monthly": 12, "annual": 1}

# Below this, a figure labelled "annual" is not plausibly a yearly salary.
ANNUAL_FLOOR = {"in": 100_000, "us": 15_000, "ca": 15_000, "au": 15_000, "gb": 10_000,
                "mx": 60_000, "br": 15_000, "pl": 20_000, "za": 60_000}
DEFAULT_FLOOR = 8_000


def midpoint(lo: Optional[float], hi: Optional[float]) -> Optional[float]:
    vals = [v for v in (lo, hi) if v]
    return sum(vals) / len(vals) if vals else None


def to_annual(value: float, country: str, period: str = "annual") -> tuple[Optional[float], bool]:
    """Return (annual_value, was_converted). Rescales values that look hourly or monthly.
    Returns None if the value is still implausible after rescaling."""
    floor = ANNUAL_FLOOR.get(country, DEFAULT_FLOOR)
    if period != "annual":
        annual, converted = value * PERIOD_FACTOR[period], True
    elif value < floor / 50:              # e.g. 25 in a USD market: hourly
        annual, converted = value * HOURS_PER_YEAR, True
    elif value < floor / 2:               # e.g. 6,000 in a USD market: monthly
        annual, converted = value * 12, True
    else:
        annual, converted = value, False
    return (annual, converted) if annual >= floor else (None, converted)


def posting_pay(p: Posting, stated: Optional[StatedSalary], country: str):
    """Pick the best pay figure for one posting.
    Returns (annual_midpoint | None, converted, from_description).
    Adzuna's predicted salaries are ignored: they are estimates, not disclosures."""
    if (p.salary_min or p.salary_max) and not p.salary_predicted:
        mid = midpoint(p.salary_min, p.salary_max)
        annual, conv = to_annual(mid, country)
        return annual, conv, False
    if stated and (stated.min or stated.max):
        mid = midpoint(stated.min, stated.max)
        annual, conv = to_annual(mid, country, stated.period)
        return annual, conv, annual is not None
    return None, False, False


def trim_outliers(values: list[float]) -> tuple[list[float], int]:
    """Drop values more than 5x above or below the median. One pass; keeps small samples intact."""
    if len(values) < 5:
        return values, 0
    med = statistics.median(values)
    kept = [v for v in values if med / 5 <= v <= med * 5]
    return kept, len(values) - len(kept)


def quartiles(values: list[float]) -> tuple[float, float, float]:
    if len(values) == 1:
        return values[0], values[0], values[0]
    q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return q1, q2, q3
