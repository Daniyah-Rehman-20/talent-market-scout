# Talent Market Scout

Enter a role and location to see which employers are hiring, which skills appear in job ads and how much salary evidence is available. The app asks follow-up questions when the search is too broad.

[Watch the walkthrough (MP4, 2 min 28 sec)](https://github.com/Daniyah-Rehman-20/talent-market-scout/releases/download/live-v1/Scout-live.mp4) · [Write-up](docs/WRITEUP.md) · [Graph](docs/graph.md)

## Two searches with live Adzuna data

| Request | What happened | Title matches | Usable salaries |
| --- | --- | ---: | ---: |
| [Data Analyst, Bangalore](samples/01_clear_data-analyst-bangalore/brief.md) | Searched immediately | 62 of 99 | 6 |
| [Engineer, Texas](samples/02_ambiguous_engineer-texas/brief.md) | Asked for the job title and city. Resumed with Software Engineer in Houston, TX | 86 of 95 | 10 |

Both examples used rules mode. Counts change as ads expire. Each [sample folder](samples/) contains the Markdown brief, structured JSON and question log.

## Run locally

Tested with Python 3.12. From the project directory on Windows, run these commands in PowerShell.

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    if (!(Test-Path .env)) { Copy-Item .env.example .env }

On macOS or Linux run the following.

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    cp -n .env.example .env

Add ADZUNA_APP_ID and ADZUNA_APP_KEY to the local .env file using your [Adzuna developer account](https://developer.adzuna.com/). Keep that file private.

On Windows double-click Start-Scout.cmd. For the commands below, activate the virtual environment first. On Windows use .\.venv\Scripts\Activate.ps1.

    python -m streamlit run app.py --server.address 127.0.0.1

Open http://127.0.0.1:8501. Select an example and press **Start**. For Texas, enter **Software Engineer** and **Houston, TX**, then press **Continue**. Scroll down for downloads. Use **Start over** to try another search.

## Command line

    python -m scout.cli "Data Analyst, Bangalore" --rules --out runs/bangalore
    python -m scout.cli "Engineer, Texas" --rules --out runs/texas

Omit the --rules flag to use the model path. Configure the provider key and model IDs in .env first. The default adapter is langchain-anthropic. Use --approve-plan to review the search before it runs.

## How the graph works

The UI defaults to rules mode. The CLI defaults to the model path. Both use the same LangGraph routing, LangChain search tool, checkpoint and aggregation code.

* In rules mode, scout/rules.py checks broad titles and locations, pages through Adzuna results and matches known skills in titles and snippets. For unfamiliar locations the app asks for a country code.
* In model mode, scout/nodes.py uses structured responses to assess the request, plan searches, extract facts and write the report. The model chooses tool calls. This path has offline test coverage only.
* The graph can broaden a sparse search twice. Matching titles go to parallel batches of up to 40 ads. Python computes the statistics and excludes predicted pay. Fewer than five usable salaries means no suggested band.

## Tests and limitations

    python -m pytest -q

The 21 automated tests use simulated responses. The two saved live searches were also checked in the browser. See [the write-up](docs/WRITEUP.md) for observations.

A title match can miss related roles. Short snippets hide skills. The rules outlook uses a threshold of 15 competing ads and cannot estimate applicant supply. Confidence labels describe sample coverage. The salary conversion heuristic can misread unusual pay periods. Paused searches are lost when the process exits.
