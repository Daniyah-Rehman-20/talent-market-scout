# Talent Market Scout

Enter a role and location to get a brief based on live Adzuna job ads. The app can stop to clarify the request or let you edit the search plan. It exports Markdown, JSON and a separate record of the questions and answers.

[Watch the Qwen walkthrough](https://github.com/Daniyah-Rehman-20/talent-market-scout/releases/download/qwen-v1/Scout-Qwen.mp4) · [Write-up](docs/WRITEUP.md) · [Graph](docs/graph.md)

## Two live searches

Both runs used **Qwen3-0.6B** on a local llama.cpp server and real Adzuna results. The model calls the LangChain tool through a local OpenAI-compatible endpoint. No OpenAI or Anthropic account was used for these runs.

| Request | How it ran | Title matches | Usable salaries |
| --- | --- | ---: | ---: |
| [Data Analyst, Bangalore](samples/01_clear_data-analyst-bangalore/brief.md) | No questions | 62 of 98 | 5 |
| [Engineer, Texas](samples/02_ambiguous_engineer-texas/brief.md) | Clarified as Software Engineer in Houston, TX | 85 of 94 | 10 |

These are snapshots. Counts change as ads expire. See [samples](samples/) for the JSON behind each brief.

## Windows setup

Tested on Windows x64 with Python 3.12. Open PowerShell in the project folder.

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    if (!(Test-Path .env)) { Copy-Item .env.example .env }

Add ADZUNA_APP_ID and ADZUNA_APP_KEY from the [Adzuna developer portal](https://developer.adzuna.com/) to .env. Keep that file private. For the local model, run this once.

    .\.venv\Scripts\python.exe -m scripts.local_server --install

This downloads about 665 MB from [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) and [Qwen](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF). The installer verifies both SHA-256 checksums, stores the files in the ignored .local-llm directory and starts a loopback server on port 18417.

Double-click **Start-Scout.cmd**. On subsequent launches it starts the installed model if necessary. Visit http://127.0.0.1:8501 and select **Local Qwen3**. Click an example, then **Start**. For the Texas example, enter Software Engineer and Houston, TX. Click **Continue**. A CPU run may take several minutes. Download the three files below the report.

## Other platforms and CLI

With Python 3.12, create and activate a virtual environment and install requirements.txt. On macOS or Linux use a native llama.cpp build and the Q8_0 GGUF from the Qwen link above.

    llama-server -m Qwen3-0.6B-Q8_0.gguf --alias qwen3 --host 127.0.0.1 --port 18417 -c 8192 -np 1 -t 4 --jinja --reasoning off --no-webui

With the model running and the environment activated, use any of these commands.

    python -m streamlit run app.py --server.address 127.0.0.1
    python -m scout.cli "Data Analyst, Bangalore" --local --out runs/bangalore
    python -m scout.cli "Engineer, Texas" --local --out runs/texas
    python -m scripts.run_samples
    python -m pytest -q

The sample script saves new results under runs/. Use --approve-plan for an editable plan. The CLI also accepts --rules for deterministic searches. Omitting both flags uses the separate cloud adapter and requires a configured provider. The UI puts the local model first when available. The 25 offline tests require no credentials.

## What the model decides

LangGraph routes requests and checkpoints the thread. In scout/local.py, Qwen classifies scope alongside rules for broad titles and locations. It selects the date window and proposes a related title. LangChain binds search_jobs to the model. The graph controls pagination, enforces the reviewed location and limits broadening to two retries. Each local batch contains at most 20 title matches. LangGraph dispatches them with Send. The default CPU server processes one inference request at a time.

Qwen proposes skill terms from snippets and selects an outlook and a priority for the brief. Python checks literal mentions, adds dictionary matches, counts each skill once per ad and computes pay statistics. Pydantic validates the output. Templates keep numerical statements tied to those statistics.

## Limitations

Short descriptions hide skills. Literal matching can count a mention that is not a requirement. The local path uses title words for relevance and structured salary fields for pay. It excludes predicted pay and estimates the period of unusually small numbers. Seniority and work mode inform planning but are not strict filters. Currency conversion is unavailable. A demand-side outlook cannot measure candidate availability. In-memory checkpoints are lost on restart.
