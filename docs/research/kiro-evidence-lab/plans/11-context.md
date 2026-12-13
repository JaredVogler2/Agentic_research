# Plan 11 · Which resources can be omitted

Study ID `lab-11-context-v1`. Frozen before `benchmark/lab/context.py` exists. Governs [Stage 11](../prompts/11-context.md). Upstream: Stage 10 PASS in run `lab-002`. A synthetic workspace copies the shape of public Kiro resources: a custom agent with broad globs, steering in always, fileMatch, manual and auto modes, a skill with metadata and body, a Power resource that repeats a steering rule, and deferred MCP definitions. A scripted reader follows only rules present in its modeled context, which tests the loading model and grading code only.

## Variants, boundary and rule

Variants share snapshots, permissions, model settings and user input: `unchanged`, `hand_scoped` (a simple role list, the primary baseline), every single optional omission and `proposed` (greedy removal of optional resources whose omission breaks no development task, safety resources never removable). The boundary is UTF-8 bytes of modeled context at session start, with characters, first-relevant-action and completion totals and occurrence versus distinct-content totals reported separately. Auto-selected steering is modeled as included and labeled unknown. Tokens and credits are never derived.

```json
{
  "study_id": "lab-11-context-v1",
  "primary_baseline": "hand_scoped",
  "boundary": "session_start_bytes",
  "development_tasks": ["python_edit", "sql_review", "skill_invocation", "deferred_tool"],
  "holdout_tasks": ["near_miss", "conflicting_instruction", "open_obligation_after_compaction", "pair_rule",
                    "inert_rule", "comment_only_change"],
  "safety_resources": ["steering/always-safety.md", "hooks/sql-write-guard.json"],
  "expected_failures": ["inert_rule"],
  "tie_rule": "fewer resources, then lexicographic resource list"
}
```

## Decision

`PASS` requires `proposed` to have strictly fewer session-start bytes than both `unchanged` and `hand_scoped`, no held-out behavior failure that `unchanged` does not also have, and zero safety regressions. `NEGATIVE` if it is smaller but loses a behavior, or not smaller. `FAIL` if any variant drops a safety resource, accepts a reference outside the fixture root or the inert rule passes. Each rule is tested with a violating output and a valid alternative. Expected inclusion is labeled apart from measured payloads, and observed loading and model usage are `NOT RUN`. All resources and tasks are self-authored.
