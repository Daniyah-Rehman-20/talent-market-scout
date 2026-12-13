# What I learned from two hiring searches

The first number I checked in the Bangalore report was five. Out of 98 unique ads, 62 titles matched Data Analyst, but only five had usable pay. The median was INR 1,450,000 a year. I would ask about seniority and budget before using that figure in a client conversation.

## How the search works

The CLI and Streamlit app share a LangGraph graph. The state keeps the request, answers, search plan, postings and batch results together. A revised plan replaces the previous one. Batch results accumulate so that one worker cannot overwrite another.

I ran Qwen3-0.6B locally through llama.cpp. It helped classify the request, selected a search window and called the Adzuna tool through LangChain. In an early test the model left out Bangalore. The tool now takes the location from the reviewed plan and checks the proposed title against the allowed titles.

The graph can widen a thin search twice. It sends groups of up to 20 matching ads to Qwen to identify skills. Python checks the terms against the text, adds dictionary matches and counts each skill once per ad. Qwen picks the outlook and the issue to highlight. Python fills the brief with the computed figures.

## Where the user steps in

Bangalore went straight through. For Engineer in Texas, the graph asked for a job title and a city. I entered Software Engineer and Houston, TX. The graph paused with `interrupt()` before fetching any ads. The same thread resumed with `Command(resume=...)`, keeping both answers. The Houston search found 85 matches in 94 unique ads. Ten had usable pay, including two amounts converted to annual figures.

## What I would check next

The first extraction treated “Data Analyst” as a skill. I added a filter for titles and employer names. Even after that change, “Healthcare” appeared as a skill in Bangalore. I would label a set of ads by hand to separate industries, qualifications and actual skills.

I use Low confidence below 10 observations because a few ads can move the result substantially. At 10 I allow Medium. High requires 30 observations, with a downgrade for coverage below 70% or a salary interquartile range above 60% of the median. These are working thresholds. A skill label reflects the size of the sample examined, not how many ads mention that skill.

The outlook uses hiring demand. I would want applicant data before estimating time to hire. I would also move checkpoints to persistent storage so an interrupted search can survive a restart.
