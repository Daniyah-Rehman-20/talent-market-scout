"""All tunable numbers live here so they can be explained in one place."""
import os

from dotenv import load_dotenv

load_dotenv()

# Countries the Adzuna API covers, with the currency its salaries are quoted in.
ADZUNA_COUNTRIES = {
    "at": "EUR", "au": "AUD", "be": "EUR", "br": "BRL", "ca": "CAD", "ch": "CHF",
    "de": "EUR", "es": "EUR", "fr": "EUR", "gb": "GBP", "in": "INR", "it": "EUR",
    "mx": "MXN", "nl": "EUR", "nz": "NZD", "pl": "PLN", "sg": "SGD", "us": "USD",
    "za": "ZAR",
}

MODEL = os.getenv("SCOUT_MODEL", "anthropic:claude-sonnet-5-5")
FALLBACK_MODEL = os.getenv("SCOUT_FALLBACK_MODEL", "anthropic:claude-haiku-5-5")

MAX_CLARIFY_ROUNDS = 2   # after this many pauses, proceed with stated assumptions
MAX_BROADEN = 2          # spec: broaden at most twice
MIN_RELEVANT = 15        # fewer relevant postings than this triggers a broaden
DEFAULT_TARGET = 100     # postings the plan aims for
BATCH_SIZE = 40          # postings per LLM analysis call
MAX_ANALYSED = 400       # hard cap on postings sent to analysis (cost guard)
MAX_TOOL_ROUNDS = 4      # model <-> tool loops per fetch attempt
MAX_TOOL_CALLS_PER_ROUND = 8
DESC_CHARS = 700         # description characters sent to the LLM per posting

# Confidence thresholds (see docs/WRITEUP.md for the reasoning)
HIGH_N = 30
MEDIUM_N = 10
WIDE_SPREAD = 0.6        # IQR / median above this downgrades High to Medium
MIN_COVERAGE = 0.7       # share of postings the LLM actually analysed
MIN_PAY_N_FOR_BAND = 5
