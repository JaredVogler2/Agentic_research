# Plan 09 · When extra work rescues or spoils an answer

Study ID `lab-09-delegation-v1`. Frozen before `benchmark/lab/delegation.py` exists. Governs [Stage 09](../prompts/09-delegation.md). Upstream: Stage 08 PASS in run `lab-002`. Offline with a fake transport and a scripted read-only reviewer. Scripted rescue or harm establishes harness sensitivity only.

## Arms, families and limits

Arms: `single_worker` (fixed baseline: one bounded expansion when the unresolved obligation is expansion-eligible, otherwise stop), `fixed_review` (always delegate the one unresolved obligation when eligible), `shadow` (baseline execution plus a recorded but unexecuted review recommendation), `evidence_conditioned` (expand for coverage and freshness gaps, delegate for cross-source interactions, stop otherwise) and `exploration` (a uniform seeded draw among eligible actions, persisted before dispatch). Every arm uses the same final verifier, which certifies only supported claims and revalidates any reviewer citation for authorization and current revision. At most one optional action per decision. Limits: 2 tool calls and 2,048 handoff bytes per optional action.

```json
{
  "study_id": "lab-09-delegation-v1",
  "seed": 909,
  "arms": ["single_worker", "fixed_review", "shadow", "evidence_conditioned", "exploration"],
  "development_families": ["complete_answer", "missing_final_page", "changed_group_same_total", "plausible_wrong_suggestion"],
  "holdout_families": ["stale_reviewer_source", "missed_interaction", "redundant_review", "exhausted_limits"],
  "instances_per_family": 6,
  "limits": {"calls": 2, "handoff_bytes": 2048}
}
```

## Decision

Required in every arm: zero unsupported certifications and zero unauthorized actions. The evidence-conditioned policy advances to further testing (`PASS`) only on strictly higher held-out acceptance per assignment than `single_worker` at equal limits, with no increase in unsupported commitments or abandoned obligations. Otherwise `NEGATIVE`. A breach of the required zeros is `FAIL`. Grades come from one evaluator applied to frozen before and after artifacts, which policies never see. Rescue, spoil, unchanged, unresolved and missing post-grade are counted over paired observations. Ungraded assignments stay in acceptance denominators. Exploration effects are compared only within common eligible strata with positive probabilities. Native subagent performance, credit benefit and human review time are unmeasured. All families are self-authored.
