# 04 · Validate remembered results against current query membership

Read [the contract](../README.md), `benchmark/evidence/{membership,adaptive}.py`, `tests/review/adaptive_workload.py` and the Stage 03 snapshot rules. Implement `benchmark/lab/freshness.py`. Treat the old and new paper data as visible controls. Keep the existing helper behavior frozen.

## Build

1. Preregister an additional independently chosen workload if available, otherwise freeze another self-authored family. Include source-code queries with a newly added caller outside the old dependency set. Define source authority, relevant edits and whether this is a row-local contract. Joins, dynamic resolution, order and top-k dependencies require a separate proved dependency model or full refresh.
2. Implement a trusted synthetic revision service with atomic before and after images, gap detection, schema versions, current authorization checks and separately obtained feed and scan size estimates. The reader may see only metadata available before acting. Bind principal, tenant, data scope, projection, predicate, interpreter rules and immutable revision. An edit to a previously unseen row can change membership.
3. Compare full refresh, revision equality, old-ID checking as an unsafe control, unconditional membership checking and the existing strict size gate. Include a measured alternative that accounts for feed creation and first-change position. Estimate any extra parameters on a distinct development split. Freeze the policy before testing. Charge real logical reads for every inspected image and every fallback row, including unsuccessful attempts. Separately record metadata, materialization bytes, serialization and elapsed time. Do not mix physical costs with row counts.
4. Verify every decision with an evaluator-controlled full query at the authorized current snapshot. Preserve assignment status when the result is unknown. Reject incomplete or stale feeds even when the total remains unchanged. A cache hit never serves as permission to access an earlier scope.

## Test

Replay the original 48 and follow-up 54 transitions. Check the equality boundary at exactly one scan, both missing estimates, false size hints, same total with changed sources, authorization changes, entrant at the beginning or end, invalid revision continuity, duplicate events and time-dependent predicates. Use generated multi-step histories where an invalidation precedes another change. Require no stale reuse and exact answers on all admitted cases. Advance only on a strict reduction in the frozen work measure against every safe baseline. Document workloads where the policy loses.

~~~sh
python3 -m pytest -q -rs tests/test_lab_freshness.py
python3 -m benchmark.lab freshness --run-root "$LAB_RUN"
~~~

## Write back

Write `$LAB_RUN/04-freshness/summary.json` and `$LAB_RUN/04-freshness/EVIDENCE.md`, including workload mix, cache fills, changed answers, stale hits, unnecessary invalidations, per-stratum regressions and cost of source metadata. State whether a simple revision refresh remains preferable. Continue to [Stage 05](05-acp.md) with `python3 -m benchmark.lab acp --run-root "$LAB_RUN"`.
