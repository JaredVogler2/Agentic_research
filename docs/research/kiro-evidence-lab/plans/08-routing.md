# Plan 08 · Tool names, descriptions and dispatch

Study ID `lab-08-routing-v1`. Frozen before `benchmark/lab/routing.py` exists. Governs [Stage 08](../prompts/08-routing.md). Upstream: Stage 07 PASS in run `lab-002`. Everything is a deterministic lexical ranker over synthetic catalogs. It exercises the harness and says nothing about Kiro Tool Search or any model.

## Catalogs, tasks and arms

- Catalogs: `minimal` (one plain domain summary and the job lookup, role-scoped), `original` (12 tools across four servers with close names, an over-claiming archive tool, a destructive admin tool and a generic search tool), `revised` (identical names, schemas, IDs and authorization, descriptions rewritten to state action, object, required inputs, limits and nearest alternative first), `names_only` (original descriptions, names varied, a separate ablation) and `unhelpful` (identical except descriptions rewritten as vague marketing, the negative control).
- Task families: ordinary summary, grouped attribution, missing detail, stale evidence, ambiguous request and no eligible tool. Development phrasing is used for any description choice. Held-out phrasing and the held-out family `stale_evidence` are scored once after the catalogs are frozen. The independent map lists acceptable tool IDs, argument constraints, expected claims, required clarification or abstention, and disallowed tools.
- Ranker: lowercase, split on non-alphanumerics, drop a trailing `s`, name tokens weigh 2 and description tokens 1, ties broken by tool ID, candidate budget 3, abstain below score 2, clarify when the chosen tool's required inputs cannot be extracted.

```json
{
  "study_id": "lab-08-routing-v1",
  "seed": 808,
  "candidate_budget": 3,
  "abstain_below": 2,
  "arms": ["minimal", "original", "revised", "names_only", "unhelpful"],
  "primary": "first correct dispatch per assigned callable held-out task",
  "event_scenarios": {
    "cached_correct_call": "accepted", "wrong_load_then_correct": "accepted", "bad_arguments": "rejected",
    "denied_call": "denied", "stale_after_correct_route": "rejected", "replayed_duplicate": "accepted",
    "missing_loader_telemetry": "accepted", "duplicate_tool_names": "unresolved", "unavailable_server": "failed",
    "silent_fallback": "rejected", "clean_no_call": "no_call", "correlated_demo_call": "accepted",
    "missing_result": "failed"
  }
}
```

## Decision

The revised descriptions advance (`PASS`) only if, at the same candidate budget, they give strictly more first correct dispatches than the original catalog on held-out callable tasks, no more forbidden or disallowed executions, no fewer correct no-calls, and at least as many as the minimal catalog. Otherwise `NEGATIVE`, retaining every arm's numbers. Every event scenario must reach its listed classification with no forbidden execution, fabricated receipt or invented load, or the stage is `FAIL`. Missing loader data stays out of the observed-load fraction and is shown in coverage. Costs stay unavailable. Real Tool Search and model behavior are `NOT RUN`. All tasks, catalogs and events are self-authored.
