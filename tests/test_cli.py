import json
import os
from pathlib import Path

import pytest

from scout.cli import main
from scout.models import MarketBrief


@pytest.mark.parametrize("request_text,role,city,country,answers", [
    ("Data Analyst, Bangalore", "Data Analyst", "Bangalore", "in", []),
    ("Engineer, Texas", "Software Engineer", "Houston, TX", "us",
     ["Software Engineer", "Houston, TX"]),
])
def test_cli_exports(world, tmp_path, request_text, role, city, country, answers):
    out = tmp_path / role
    main([request_text, "--out", str(out)] +
         [arg for answer in answers for arg in ("--answer", answer)])
    brief = MarketBrief.model_validate_json((out / "brief.json").read_bytes())
    questions = json.loads((out / "questions.json").read_bytes())
    assert [q["answer"] for q in questions] == answers
    assert set(world.queries) == {(role, city, country)}
    assert (brief.role, brief.location, brief.status) == (role, city, "complete")
    assert brief.stats.n_relevant == 100
    md = (out / "brief.md").read_text(encoding="utf-8")
    assert role in md and city in md
    if os.getenv("SCOUT_EXPORT_FIXTURES") == "1":
        dest = Path("samples/offline") / ("02_texas" if answers else "01_bangalore")
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "brief.md").write_text("> Synthetic test data. No live API calls.\n\n" + md,
                                       encoding="utf-8")
        data = {"_source": "Synthetic test data", **brief.model_dump(mode="json")}
        (dest / "brief.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        (dest / "questions.json").write_bytes((out / "questions.json").read_bytes())
