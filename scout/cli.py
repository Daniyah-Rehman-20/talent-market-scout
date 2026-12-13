"""Command line runner. Handles the pause by asking in the terminal, or from --answer flags."""
import argparse
import json
from pathlib import Path

from .models import HiringRequest, Settings
from .runner import ScoutSession


def main(argv=None):
    ap = argparse.ArgumentParser(description="Talent Market Scout")
    ap.add_argument("request", nargs="?", help='"Role, Location" for example "Data Analyst, Bangalore"')
    ap.add_argument("--role"), ap.add_argument("--location")
    ap.add_argument("--seniority"), ap.add_argument("--work-mode"), ap.add_argument("--currency")
    ap.add_argument("--approve-plan", action="store_true", help="pause to review the search plan")
    ap.add_argument("--target", type=int, default=100)
    ap.add_argument("--answer", action="append", default=[],
                    help="pre-supplied answers, used in order (repeatable); prompts if they run out")
    ap.add_argument("--out", help="directory to write brief.json, brief.md and questions.json")
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--local", action="store_true", help="Run Qwen on llama.cpp")
    modes.add_argument("--rules", action="store_true", help="Use live job data without a model")
    a = ap.parse_args(argv)

    if a.local:
        from .local import ready
        if not ready():
            ap.error("Qwen is unavailable. Start the server with python -m scripts.local_server")
    role, location = a.role, a.location
    if a.request and not (role and location):
        role, _, location = a.request.rpartition(",")
    if not (role and location):
        ap.error('give "Role, Location" or --role and --location')
    req = HiringRequest(role=role.strip(), location=location.strip(), seniority=a.seniority,
                        work_mode=a.work_mode, currency=a.currency)

    session = ScoutSession()
    step = session.start(req, Settings(local_llm=a.local, rules_only=a.rules, require_plan_approval=a.approve_plan, target_postings=a.target))
    answers = list(a.answer)
    asked = []
    while step.kind != "done":
        if step.kind == "clarify":
            replies = []
            for q in step.payload["questions"]:
                if answers:
                    ans = answers.pop(0)
                    print(f"? {q}\n> {ans}")
                else:
                    ans = input(f"? {q}\n> ")
                replies.append(ans)
                asked.append({"question": q, "answer": ans})
            step = session.resume(replies)
        else:  # plan_review
            print("Proposed search plan:\n" + json.dumps(step.payload["plan"], indent=2))
            raw = input("Press Enter to approve, or paste JSON edits (title_variants, where, max_days_old):\n> ")
            step = session.resume(json.loads(raw) if raw.strip() else {})

    print("\n" + step.markdown)
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "brief.json").write_text(step.brief.model_dump_json(indent=2), encoding="utf-8")
        (out / "brief.md").write_text(step.markdown, encoding="utf-8")
        (out / "questions.json").write_text(json.dumps(asked, indent=2), encoding="utf-8")
        print(f"Saved to {out}/")


if __name__ == "__main__":
    main()
