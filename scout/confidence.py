"""Confidence tags are set by code from evidence size and consistency, never by the LLM."""
from typing import Optional

from . import config


def tag(n: int, *, spread: Optional[float] = None, coverage: float = 1.0) -> str:
    """n: postings behind the finding. spread: IQR/median for pay findings (None otherwise).
    coverage: share of postings the LLM analysed successfully."""
    if n < config.MEDIUM_N:
        return "Low"
    if n < config.HIGH_N:
        return "Medium"
    if (spread is not None and spread > config.WIDE_SPREAD) or coverage < config.MIN_COVERAGE:
        return "Medium"
    return "High"
