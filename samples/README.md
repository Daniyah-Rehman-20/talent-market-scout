# Sample runs

Generate both runs with real keys (each folder gets brief.json, brief.md and questions.json):

    python -m scripts.run_samples

1. 01_clear_data-analyst-bangalore: a clear request that goes straight through, no pause.
2. 02_ambiguous_engineer-texas: triggers the clarifying pause. questions.json holds what the agent asked and the answers given.
The offline subdirectory contains synthetic CLI test output only. The live commands above write to separate directories.
