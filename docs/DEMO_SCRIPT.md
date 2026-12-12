# Demo walkthrough (about 3 minutes)

Record the screen with the terminal and editor side by side. Have `.env` filled in and both sample runs generated beforehand.

0:00 to 0:20. What it does.
Say: it takes a hiring request and returns a market brief a CSM can hand to a client. Show `python -m scout.cli "Data Analyst, Bangalore"` finishing, then open `samples/01_.../brief.md`.

0:20 to 1:00. The graph.
Open `scout/graph.py` next to `docs/graph.md`. Trace the path once. Point at the two conditional edges: `route_clarity` and `route_enough`. Mention the `fetch_agent` to `run_tools` loop and the `Send` fan-out to `analyse_batch`.

1:00 to 1:30. State.
Open `scout/state.py`. Say why `postings`, `clarifications` and `batch_results` have reducers: parallel batches write at the same time. Say which fields are overwritten and which are appended.

1:30 to 2:10. The pause.
Run `python -m scout.cli "Engineer, Texas"`. When it asks, answer. Open `ask_user` in `scout/nodes.py`: `interrupt()`, the checkpointer, `Command(resume=...)`, and why the node re-runs from the top on resume.

2:10 to 2:40. Why code does the counting.
Open `run_tools` (the model sees a summary, not postings) and `scout/analysis.py` (counts, salary normalisation, confidence in code). Say that the LLM extracts facts and Python computes numbers.

2:40 to 3:00. Failure modes and next steps.
Give the two biggest from `docs/WRITEUP.md`: truncated descriptions undercount skills, and the outlook is a demand-side guess. Close with the labelled evaluation set as the next thing to build.
