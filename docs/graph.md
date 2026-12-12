# Graph

Generated with `build_graph().get_graph().draw_mermaid()`. Dotted lines are conditional edges.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	intake(intake)
	assess_request(assess_request)
	ask_user(ask_user)
	plan_search(plan_search)
	review_plan(review_plan)
	fetch_agent(fetch_agent)
	run_tools(run_tools)
	assess_postings(assess_postings)
	broaden_search(broaden_search)
	aggregate(aggregate)
	write_brief(write_brief)
	analyse_batch(analyse_batch)
	__end__([<p>__end__</p>]):::last
	__start__ --> intake;
	aggregate --> write_brief;
	analyse_batch --> aggregate;
	ask_user --> assess_request;
	assess_postings -.-> aggregate;
	assess_postings -.-> analyse_batch;
	assess_postings -.-> broaden_search;
	assess_request -.-> ask_user;
	assess_request -.-> plan_search;
	broaden_search --> fetch_agent;
	fetch_agent -.-> assess_postings;
	fetch_agent -.-> run_tools;
	intake --> assess_request;
	plan_search -.-> fetch_agent;
	plan_search -.-> review_plan;
	review_plan --> fetch_agent;
	run_tools --> fetch_agent;
	write_brief --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```
