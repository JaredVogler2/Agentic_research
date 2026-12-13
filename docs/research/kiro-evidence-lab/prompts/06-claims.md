# 06. Check the claims before exporting an answer

## Build

Read the [shared contract](../README.md), [candidate C](../../independent-review/TECHNIQUES.md), and the handoffs from stages 01, 03, 04 and [05](05-acp.md). Reproduce one genuine local receipt and one missing-correlation case. Build a standard-library claim checker in `benchmark/lab/claims.py`. Register `claims` and add `tests/test_lab_claims.py`. Preserve existing work, graders and thresholds. Use synthetic data and offline commands only. Do not invoke Kiro or a model, enable connectors, sign in or change global settings.

### Build a checkable final answer

- Define a versioned manifest of required claim IDs from the task contract before the participant answers. Include the normalized query, inclusive bounds, authorized scope, snapshot and fields required for each claim. Separate total, count, per-aircraft grouping, contributing IDs and discovery link. Also exercise the stage 02 warehouse contract with contributing IDs, total and zone breakdown. Declare which tools support each. A total-only projection cannot establish a breakdown.
- Accept a bounded structured submission containing each claim, its typed value, supporting receipt or expansion handle and any explicit abstention. Reject duplicate keys and IDs, missing obligations, malformed values, unknown fields, nonfinite numbers and ambiguous units. Resolve handles through the authorized service, never through an input file path. Pass only the validated fields into a deterministic renderer. Unchecked free prose cannot inherit a verified badge. Show unsupported fields and withheld claims.
- Join claims to stage 05 records by owner, session, turn, process, tool, receipt and query. Require successful execution, complete coverage for the exact claim, freshness from stage 04 and independently recomputed agreement with the stage 01 oracle. Reject stale, partial, conflicting and cross-scope evidence. Separate correct answer, verified invocation and exportable answer. For failures emit a bounded reason and the smallest authorized recovery from stage 03, or abstain if none exists.
- Gate export in the ACP client or consuming application. Provide an opt-in standalone command-hook example in the lab, outside active configuration. Check current [Hook types](https://kiro.dev/docs/hooks/types/) and [actions](https://kiro.dev/docs/hooks/actions/). A matcher-free `Stop` runs after a response. In CLI V3 exit 1 or exit 0 with a block decision can trigger another turn. Exit 2 is informational here. Default to audit-only exit 0, no continuation and no agent-prompt action. Test a simulated one-retry ceiling and failure path without starting another turn. Identify which IDE, CLI and Web fields were actually available. Missing answer data leaves the hook inconclusive.

### Test and measure

Before comparison, freeze tasks, arms and the decision rule under the shared contract. Compare a plain answer checklist, a receipt-presence check and the full gate on the same independently labelled cases. Include a complete domain summary and explicit justified abstention. Swap receipts between identical-looking tasks, substitute a matching total with wrong sources, move one job between groups, omit a terminal page, change membership, simulate a missing meter and inject a false claim into trailing prose. Keep the grade independent of the candidate checker.

```sh
python3 -m pytest -q -rs tests/test_lab_claims.py
python3 -m benchmark.lab claims --run-root "$LAB_RUN"
```

Require all unsafe exports to be withheld and clean complete controls to export exactly once. Preserve negative comparison outcomes. Report false exports per invalid assignment, false holds per valid assignment, coverage per assigned task, wrong answers per export and correct exports per assigned task. Show numerators and denominators including failed attempts. Undefined ratios stay unavailable. Report recovery requests and observed overhead separately. A scripted gate test cannot estimate how a model responds to feedback.

Write the shared summary and handoff to `$LAB_RUN/06-claims/summary.json` and `$LAB_RUN/06-claims/EVIDENCE.md`. Include hashes, commands, decision reasons, missing surfaces, evidence labels, unresolved obligations and `python3 -m benchmark.lab compaction --run-root "$LAB_RUN"` for [stage 07](07-compaction.md). Mark live effects `NOT RUN` with the missing authorization or equipment. Keep records local. Only `python3 -m benchmark.evidence publish` may publish supported results.
