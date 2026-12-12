# Talent market scout: write-up

## Architecture

The agent is one LangGraph `StateGraph` with a single typed state (`scout/state.py`). Each field has one writer. The fields several nodes write to (`postings`, `clarifications`, `batch_results`, `warnings`) carry explicit reducers, so parallel batches can write at the same time without overwriting each other.

The flow is: intake, assess_request, an optional ask_user pause, plan_search, an optional plan-review pause, a fetch_agent and run_tools loop, assess_postings, then either broaden_search or a parallel fan-out of analyse_batch tasks, then aggregate and write_brief. The two required decisions are conditional edges: `route_clarity` (ask or skip) and `route_enough` (fetch again or analyse). Batches use `Send`, one task per 40 postings, so a 400-posting run is ten parallel LLM calls merged by `aggregate`.

I split the work by what each side does well. The LLM reads: it judges whether a request is clear, picks title variants, chooses which tool calls to make, and extracts relevance, skills and any pay written in the text of each posting. Python counts: deduplication, salary normalisation, medians and quartiles, counting skills once per posting, merging variants like Postgres and PostgreSQL, and setting confidence tags. The brief writer receives the finished numbers and chooses only wording, a title, lead skills and the outlook. This costs some flexibility. In return, every number in the brief can be traced to code, and a model error cannot change a median.

In the fetch loop the model has `search_jobs` bound as a tool and decides titles and pages. `run_tools` executes the calls, deduplicates, stores full postings in state, and gives the model only a short summary, so postings never fill its context window.

Confidence tags come from code. High means 30 or more postings behind the finding, Medium 10 to 29, Low under 10. High drops to Medium if the pay spread (IQR divided by median) is above 0.6 or if fewer than 70% of postings were analysed. Thirty is a convention, not a guarantee: at n=30 a skill share can still be off by about 18 points either way.

## Human-in-the-loop

`ask_user` calls `interrupt()` with the questions. The checkpointer (`MemorySaver`) stores the state under a thread id and the graph stops. The caller sends `Command(resume=answers)` on the same thread. LangGraph re-runs `ask_user` from its first line, `interrupt()` now returns the answers, the node records them as question and answer pairs, and an edge returns to `assess_request`, which can ask again. Two rounds is the cap; after that the agent proceeds and lists its guesses under run notes. Because the node restarts from the top on resume, nothing with side effects sits above the `interrupt()` call. A second, optional pause shows the search plan and accepts edits before any API call is made.

## Failure modes

- Adzuna search results truncate descriptions to a snippet. Skills that appear later in a posting are missed, so skill shares are lower bounds. This is the largest accuracy problem.
- Pay figures come only from postings that disclose pay, which are not a random sample. I exclude Adzuna's predicted salaries because they are estimates, so in some markets the band rests on few postings.
- The hiring outlook is a demand-side guess. Postings contain no information about how many candidates exist. The brief says so, but the label still sounds more certain than the data allows.
- Relevance starts with a title-token match, and the LLM can only remove false positives. Postings with unusual titles are never seen, and I have not measured how many.
- Separate batches can label the same skill differently. The alias table is short, so uncommon variants stay split.
- Hourly and monthly detection uses thresholds. A low annual figure can be read as monthly and inflated.
- There is no currency conversion. A request for another currency gets a warning only.
- Deduplication keys on company, title and location, so one ad posted to several locations counts more than once.
- The tests stub the LLM and the API. They check control flow and arithmetic, not whether the clarifier asks good questions or the extraction is accurate.

In offline CLI tests, Bangalore needed no questions. Texas paused once for two answers and resumed with a Houston software engineering search. Of 40 synthetic pay ranges, 28 passed the India salary filter and 40 passed the US filter. The reported share therefore measures usable pay and can understate disclosure. These tests establish behavior only. Live market validation remains outstanding.

## What's next

- A small hand-labelled set (about 30 postings) to measure relevance and skill-extraction accuracy, and to tune the thresholds.
- A second jobs source, or full descriptions where terms allow, to fix the truncation problem.
- A persistent checkpointer (SQLite or Postgres) so paused runs survive a restart, plus a LangGraph Store for remembered preferences such as currency.
- A check after writing that every number in an insight appears in the computed stats.
- Currency conversion with a dated rate table, and pay broken down by seniority.

