# Live sample runs

These files were downloaded from the Streamlit UI on 13 December 2026 using local Qwen3-0.6B and live Adzuna data.

| Request | Brief | Structured results | Clarifications |
| --- | --- | --- | --- |
| Data Analyst, Bangalore | [Markdown](01_clear_data-analyst-bangalore/brief.md) | [JSON](01_clear_data-analyst-bangalore/brief.json) | [No questions](01_clear_data-analyst-bangalore/questions.json) |
| Engineer, Texas | [Markdown](02_ambiguous_engineer-texas/brief.md) | [JSON](02_ambiguous_engineer-texas/brief.json) | [Two answers](02_ambiguous_engineer-texas/questions.json) |

Run `python -m scripts.run_samples` to repeat both searches under runs/. The offline directory holds synthetic test fixtures from earlier development.
