"""The jobs API as a LangChain tool. The model decides when and how often to call it."""
import json
import os
import re
import time
from datetime import datetime
from typing import Optional

import requests
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from .config import ADZUNA_COUNTRIES
from .models import Posting

BASE = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
TAG = re.compile(r"<[^>]+>")


class JobsAPIError(Exception):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


def _clean(text: Optional[str]) -> str:
    return " ".join(TAG.sub("", text or "").split())


def _to_posting(r: dict) -> Posting:
    created = None
    if r.get("created"):
        try:
            created = datetime.fromisoformat(r["created"].replace("Z", "+00:00"))
        except ValueError:
            pass
    return Posting(
        id=str(r.get("id", "")),
        title=_clean(r.get("title")),
        company=_clean((r.get("company") or {}).get("display_name")),
        location=_clean((r.get("location") or {}).get("display_name")),
        description=_clean(r.get("description")),
        created=created,
        salary_min=r.get("salary_min"),
        salary_max=r.get("salary_max"),
        salary_predicted=str(r.get("salary_is_predicted", "0")) == "1",
        contract_time=r.get("contract_time"),
        url=r.get("redirect_url"),
    )


def adzuna_search(what: str, where: str, country: str, max_days_old: int = 30,
                  page: int = 1, results_per_page: int = 50, attempts: int = 3) -> list[Posting]:
    """One Adzuna search call with backoff on 429, 5xx and timeouts."""
    app_id, app_key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        raise JobsAPIError("ADZUNA_APP_ID / ADZUNA_APP_KEY are not set", retryable=False)
    country = country.lower()
    if country not in ADZUNA_COUNTRIES:
        raise JobsAPIError(f"Adzuna does not cover country code '{country}'", retryable=False)
    params = {"app_id": app_id, "app_key": app_key, "what": what, "results_per_page": results_per_page,
              "max_days_old": max_days_old, "content-type": "application/json"}
    if where:
        params["where"] = where

    last = "unknown error"
    for i in range(attempts):
        try:
            resp = requests.get(BASE.format(country=country, page=page), params=params, timeout=15)
            if resp.status_code == 429 or resp.status_code >= 500:
                last = f"HTTP {resp.status_code}"
                wait = float(resp.headers.get("Retry-After", 2 ** i))
                time.sleep(min(wait, 10))
                continue
            if resp.status_code != 200:   # 4xx other than 429: retrying will not help
                raise JobsAPIError(f"HTTP {resp.status_code} from Adzuna", retryable=False)
            return [_to_posting(r) for r in resp.json().get("results", [])]
        except (requests.Timeout, requests.ConnectionError) as exc:
            last = type(exc).__name__      # type only: exception text can contain the URL and key
            time.sleep(2 ** i)
        except ValueError:
            raise JobsAPIError("Adzuna returned invalid JSON", retryable=True)
    raise JobsAPIError(f"Adzuna unavailable after {attempts} attempts ({last})", retryable=True)


class SearchJobsInput(BaseModel):
    what: str = Field(description="Job title keywords, e.g. 'data analyst'")
    where: str = Field(default="", description="City, state or region, e.g. 'Bangalore'. Empty for country-wide.")
    country: str = Field(description="Two-letter Adzuna country code, e.g. 'in', 'us', 'gb'")
    max_days_old: int = Field(default=30, ge=1, le=180, description="Only postings newer than this")
    page: int = Field(default=1, ge=1, le=20, description="Result page; each page holds up to 50 postings")
    results_per_page: int = Field(default=50, ge=1, le=50)


@tool("search_jobs", args_schema=SearchJobsInput)
def search_jobs(what: str, country: str, where: str = "", max_days_old: int = 30,
                page: int = 1, results_per_page: int = 50) -> str:
    """Search live job postings on Adzuna. Returns JSON: {"ok": true, "postings": [...]} or
    {"ok": false, "error": "...", "retryable": bool}. Call it once per title variant and page."""
    try:
        postings = adzuna_search(what, where, country, max_days_old, page, results_per_page)
    except JobsAPIError as exc:
        return json.dumps({"ok": False, "error": str(exc), "retryable": exc.retryable})
    return json.dumps({"ok": True, "postings": [p.model_dump(mode="json") for p in postings]})
