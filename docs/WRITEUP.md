# What I learned from the two searches

I started with a question I would ask before sharing a salary range with a client. How many ads actually gave me a number I could use?

For **Data Analyst in Bangalore**, the answer was six. The search returned 100 ads. After removing one duplicate, 62 titles matched. The median annual pay was INR 1,275,000, but six salaries are too few for me to quote that as the going rate across Bangalore. I would ask about seniority and budget first.

**Engineer in Texas** raised a different problem. A search across disciplines and cities would mix jobs that have little in common. The app asked for a specific title and a city. I used Software Engineer and Houston, TX. That left 86 matches from 95 unique ads. Ten had usable pay, including two figures the code converted to annual amounts. I would check those two against the original listings before relying on the range.

## How the search works

I used a LangGraph state graph so the command line and the web app follow the same steps. The state holds the current request, answers, search plan, postings and results. A revised plan replaces the old one. Each analysis worker adds its results to a list so another worker cannot overwrite them.

When the request needs clarification, the graph pauses at `interrupt()` before fetching jobs. The session keeps its thread ID and sends the answers back with `Command(resume=...)`. The graph checks the revised request again. The checkpoint lives in memory, so restarting the server loses a paused search.

The two saved runs used live Adzuna data and the rules option. That path checks title words and looks for known skills in each ad. The separate LLM path uses structured responses for planning, extraction and writing. I tested its routing with stand-ins. I have yet to check the quality of its decisions with a live model.

## What I would change

The Houston report lists “JPMorgan Chase” eight times and “JPMorganChase” seven times as separate employers. I would start by reviewing name variants before ranking employers. I would also read a small sample of full ads and compare them with the snippets. SQL appeared in only six Bangalore matches. I cannot tell from that count alone how often the missing part of an ad mentioned SQL.
