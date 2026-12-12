# Talent market scout

An agent that turns a hiring request such as "Data Analyst, Bangalore" into a short market brief: how much demand there is, what the role pays, which skills to lead the job ad with, a suggested title and salary band, and a hiring outlook. It pulls live postings from the Adzuna API, pauses to ask the user when a request is ambiguous, and writes the brief as JSON and Markdown.

[Download the narrated offline demo (2 min 34 sec)](https://github.com/Daniyah-Rehman-20/talent-market-scout/releases/download/offline-demo-v1/Scout-demo.mp4) · [Architecture and limitations](docs/WRITEUP.md) · [Test outputs](samples/offline)

## How it works

The agent is a LangGraph `StateGraph` (see `scout/graph.py`, and `docs/graph.md` for the diagram).

1. `intake` cleans the request.
2. `assess_request` asks an LLM whether the request is searchable. If not, `ask_user` calls `interrupt()` with 1 to 3 questions and the graph stops. The caller resumes it with `Command(resume=answers)` on the same thread, and the graph re-assesses. After two rounds it proceeds with its assumptions written down.
3. `plan_search` drafts title variants, location and date window. An optional `review_plan` pause lets the user approve or edit the plan.
4. `fetch_agent` and `run_tools` form a tool-calling loop. The model decides which `search_jobs` calls to make. Full postings are stored in state and deduplicated; the model sees only a short summary of each result.
5. `assess_postings` counts relevant postings. Too few and `broaden_search` widens the plan, at most twice. Otherwise one `analyse_batch` task per 40 postings runs in parallel through `Send`.
6. `aggregate` computes the numbers in plain Python. `write_brief` asks the LLM for the narrative and assembles the brief.

The LLM reads postings (relevance, skills, pay written in the text) and writes the narrative. Code does the counting, salary normalisation, quartiles, skill-variant merging and confidence tags, so every figure in the brief traces back to code.

## Setup

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env     # add Adzuna and LLM keys

Adzuna keys are free at https://developer.adzuna.com. The default models are Claude (`SCOUT_MODEL`, with `SCOUT_FALLBACK_MODEL` as a fallback). Any provider that `langchain.chat_models.init_chat_model` supports works; install its package and change the env vars.

## Run

    python -m scout.cli "Data Analyst, Bangalore" --out runs/da-blr
    python -m scout.cli "Engineer, Texas"                  # asks questions in the terminal
    python -m scout.cli "Engineer, Texas" --approve-plan   # also pauses on the search plan
    streamlit run app.py                                   # web UI, handles both pauses

Pre-supply answers for a repeatable run with `--answer "Software engineer" --answer "Houston"`. `python -m scripts.run_samples` regenerates the two runs in `samples/`.

## Tests

    pytest

The tests replace the LLM and the jobs API with stubs. They cover routing, pause and resume, broadening limits, batching above 200 postings, salary and skill normalisation, and failure paths. They do not measure model quality; that needs real runs.

## Layout

    scout/graph.py       wiring and routing: start here
    scout/state.py       typed state and reducers
    scout/nodes.py       node and routing functions
    scout/models.py      Pydantic schemas (LLM outputs, stats, brief)
    scout/tools.py       Adzuna search as a @tool, with backoff on 429, 5xx and timeouts
    scout/analysis.py    deterministic aggregation
    scout/salary.py, skills.py, confidence.py
    scout/llm.py         structured output with retry and a fallback model
    docs/WRITEUP.md      one-page write-up
    docs/DEMO_SCRIPT.md  talk track for the screen recording

## Known limitations

- Adzuna search results carry truncated descriptions, so skill shares are lower bounds.
- Only postings that state pay count toward pay figures. Adzuna's predicted salaries are excluded on purpose.
- Pay is reported in the country's currency. There is no currency conversion.
- The hiring outlook is a demand-side judgement. Postings say nothing about candidate supply.
- `MemorySaver` keeps paused runs in memory only. A restart loses them.
- Adzuna covers a fixed list of countries (`scout/config.py`).

## Offline verification

Run `python -m pytest -q` from the repository root. The two CLI tests exercise real graph routing and file export with simulated job and model responses. See [Bangalore](samples/offline/01_bangalore/brief.md) and [Houston](samples/offline/02_texas/brief.md). These fixtures do not establish market conditions. To regenerate them, set SCOUT_EXPORT_FIXTURES=1 before running the tests.

For live runs, set both model names to IDs available to your account and supply credentials in the ignored .env file. Inspect each brief for warnings before use.

