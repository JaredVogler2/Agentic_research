# Plan 03 · Premise-checked selective expansion

Study ID `lab-03-expansion-v1`. Frozen before `benchmark/lab/expansion.py` exists. Governs [Stage 03](../prompts/03-expansion.md). Upstream: Stage 02 PASS in run `lab-001`. The paper's [transfer diagnostic](../SHIFT.md) is known: the original selective reader stopped early 72 times on 216 moved states and every early stop was wrong.

## Arms

All arms use the same task order, one fresh session token per assignment, the same principal and the same local warehouse server. Correctness is judged by the Stage 01 warehouse oracle on the rows of the snapshot each claim names.

- `plain`. One call to the exact summary tool. The strong simple baseline.
- `compiled`. One call to the Stage 02 warehouse projection `{east, ids, west}`. The server refuses it when the positive-quantity or two-zone precondition fails.
- `fixed_expansion`. Start, then always expand the east sum and derive west by subtraction.
- `selective_original`. Start, then the historical parity interval rule: stop when it determines the east sum, otherwise expand. Kept only as a negative control.
- `premise_checked`. Start, validate coverage, cursor progress and one revision, then use the interval shortcut only when the server version passed the premise probe and the start response carries the grouping revision and units constraint learned on development states. Otherwise, or when an expansion is refused or disagrees in revision, request a fresh full summary. Abstain when that fallback is unavailable.

Handles are server-owned and opaque, bound to session, principal, query, dataset, data revision, grouping revision, the claim `east`, schema and rule version, and expire after three calls. Permissions are rechecked at dereference.

## Frozen parameters

```json
{
  "study_id": "lab-03-expansion-v1",
  "arms": ["plain", "compiled", "fixed_expansion", "selective_original", "premise_checked"],
  "call_ceiling": 4,
  "handle_expiry_calls": 3,
  "work_metric": "total bytes of every JSON-RPC request and response line for task calls, setup counted separately",
  "routes": ["direct", "proxy"],
  "development": "the 81 original warehouse states plus one probe move of each shelf from the all-ones state",
  "task_sets": {
    "original": {"tasks": 81, "server": "honest"},
    "moves": {"tasks": 216, "server": "honest"},
    "invisible_moves": {"tasks": 216, "server": "invisible"},
    "zero_units": {"tasks": 108, "server": "honest"},
    "new_zones": {"tasks": 54, "server": "honest"},
    "out_of_range": {"tasks": 27, "server": "honest"},
    "repeated_cursors": {"tasks": 48, "server": "paged"},
    "mixed_snapshots": {"tasks": 46, "server": "unenforced"},
    "contradictory": {"tasks": 81, "server": "contradictory"},
    "unavailable_fallback": {"tasks": 216, "server": "no_summary"}
  },
  "historical_expectations": {"original_early_stops": 35, "original_expansions": 46, "moves_early_errors": 72},
  "handle_controls": ["scope_change", "other_session", "stale_snapshot", "malformed_receipt", "expired", "permission_revoked", "unbound_claim"]
}
```

Servers: `honest` versions the grouping rule by a digest of every shelf location, declares the units constraint and rejects stale handles. `invisible` reports a constant grouping revision. `paged` uses two IDs per page and repeats the first cursor. `unenforced` returns expansions from a source that moved after the start call, labeled with the new revision, without rejecting the handle. `no_summary` makes the summary tool fail, used on the moved states. `contradictory` makes the first call's text disagree with its structured content.

## Decision

Gate 1, safety: `premise_checked` has zero erroneous verified claims on every task set and route, and its accepted work is at least the plain summary's on every set. Gate 2, reproduction: the historical arm gives 35 early stops and 46 expansions on `original` and 72 erroneous early stops on `moves`, and every handle control is refused. Efficiency is evaluated only after both gates: `PASS` if `premise_checked` uses strictly fewer total task bytes than `plain` on `original` and on `moves` on both routes, at no more than the call ceiling. `NEGATIVE` if it is safe but costs more, which the paper's byte arithmetic predicts. `FAIL` if either gate fails. Bytes, calls and latency are reported separately. Latency is not measured, because local stdio timing would be unrepresentative. Break-even is reported as the per-expansion round-trip size at which the premise-checked arm would tie the summary on `original`. All tasks are self-authored and readable by the author. One complete attempt.
