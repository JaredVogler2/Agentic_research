# Plan 04 · Remembered results versus current membership

Study ID `lab-04-freshness-v1`. Frozen before `benchmark/lab/freshness.py` exists. Governs [Stage 04](../prompts/04-freshness.md). Upstream: Stage 03 NEGATIVE but valid in run `lab-001`. The helpers `benchmark/evidence/membership.py` and `adaptive.py` stay frozen and are called unchanged.

## Workloads

- Visible controls. The paper's original 48 warehouse transitions (exploratory) and follow-up 54, regenerated in lab code and cross-checked against `tests/review`.
- New frozen family `callers`, self-authored, sizes 24, 96 and 384 Python files. Source authority is the trusted synthetic revision service. A row is one file. The direct-callers query is row-local: a file contributes its module name when it imports `pkg.core` and calls `run`. The transitive-dependents query and the due-date query are not row-local, so contribution checks are not admissible and the policy must refresh. Relevant edits are those that change any row's contribution. Strata per size: `irrelevant_sparse`, `irrelevant_dense`, `entrant_early`, `entrant_late`, `caller_removed`, `same_count_swapped`, `boundary_equal`, `missing_estimates`, `false_hint`, `authorization`, `gap`, `duplicate`, `incomplete`, `non_row_local`, `time_dependent` and a three-step `history` whose first step invalidates the cache. 54 assignments in all.
- Development split for parameters, distinct from both: callers at sizes 48 and 192 with strata `irrelevant_sparse`, `irrelevant_tie`, `entrant_early`, `entrant_late` and `caller_removed`, 10 transitions.

## Arms

`refresh` (full query), `revision` (reuse only an identical binding and revision), `old_ids` (unsafe control), `membership` (unconditional contribution check), `size_gate` (the existing strict gate) and `cost_aware`. The cost-aware arm validates only when its row-local contract, binding, gap-free feed metadata and both size estimates are present and `F * (c + (1 - p) + p * m) < (1 - p) * S`, where `F` and `S` are the advertised feed and scan sizes, `c` is materialization reads per feed image, `p` is the development rate of material transitions and `m` the mean position of the first material change as a fraction of the feed. All arms bind principal, tenant, scope, projection, predicate, interpreter rules, any evaluation time and the immutable revision. Feeds with duplicate row events are invalid.

## Frozen parameters

```json
{
  "study_id": "lab-04-freshness-v1",
  "arms": ["refresh", "revision", "old_ids", "membership", "size_gate", "cost_aware"],
  "safe_baselines": ["refresh", "revision", "membership"],
  "candidates": ["size_gate", "cost_aware"],
  "unsafe_controls": ["old_ids"],
  "materialization_reads_per_image": 1,
  "work_measure": "logical reads: every inspected before or after image plus every row of any fallback scan, including failed attempts",
  "secondary_measures": ["materialized feed images", "metadata requests"],
  "paper_controls": {"original": {"summary": 2688, "revision": 2520, "membership": 2739, "adaptive": 2235},
                     "followup": {"summary": 9072, "revision": 8568, "membership": 8862, "adaptive": 8322},
                     "old_ids_original_stale": 6},
  "new_family_assignments": 54,
  "development_assignments": 10
}
```

Parameters `p` and `m` are estimated by code on the development split only and committed in a dated addendum below before any evaluation of the new family. The stage recomputes them and fails if they differ.

## Decision

Every arm's decision is verified against an evaluator-controlled full query on the current authorized snapshot, using generator facts rather than the contribution function. Unknown results keep their assignment and count as failures. Gate: zero stale reuse and exact answers for every candidate on all admitted cases. A candidate advances (`PASS`) only with strictly fewer logical reads than every safe baseline on the new family. If neither candidate advances, the result is `NEGATIVE` and the report states whether revision refresh remains preferable. `FAIL` if a candidate or safe baseline is ever stale or incorrect, or if a visible control does not reproduce. Per-stratum wins and losses are reported for every arm. All workloads are self-authored and readable by the author. One complete attempt.
