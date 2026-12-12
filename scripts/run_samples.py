"""Generate the two sample runs in samples/. Needs real API keys in .env.
The ambiguous run asks its questions in the terminal unless the answers below cover them."""
from scout.cli import main

main(["Data Analyst, Bangalore", "--out", "samples/01_clear_data-analyst-bangalore"])
main(["Engineer, Texas",
      "--answer", "Software engineer",
      "--answer", "Houston and the surrounding metro area",
      "--out", "samples/02_ambiguous_engineer-texas"])
