# 03 · Ask only for evidence that resolves an ambiguity

Read [the contract](../README.md), [the transfer diagnostic](../SHIFT.md), `tests/review/transfer.py`, the Stage 01 public contract and Stage 02 certificate. Build a portable evidence-expansion policy in `benchmark/lab/expansion.py`. Keep the original unsafe reader as a negative control. Do not deploy it.

## Build

1. Freeze the comparison between an exact plain summary, a one-call compiled answer, fixed expansion, original selective expansion and your premise-checked selective method. Share task order, session budget and evidence permissions. Register the work metric as total serialized request and response bytes at matched correctness and specify a call ceiling. Keep bytes, calls, latency and any future real cost separate.
2. Add server-owned, expiring opaque handles bound to principal, authorized query, dataset, immutable revision, required claims, schema and rule version. Provide a bounded expansion tool for one unresolved claim. Reject scope changes, replay in another session, stale snapshots and malformed receipts. Never merge evidence from different revisions. When the snapshot moves, start a fresh authorized summary or abstain.
3. Compile ambiguity conditions on development examples. For a set of possible answers choose the lowest-cost authorized observation that actually separates remaining answer pairs. Use a deterministic tie rule and bounded depth. If no verified rule applies, request the full summary. Unknown scope means deny. Require proof of complete page coverage and validate cursor progress before allowing a completion claim.
4. Implement a premise check that is independent of the answer. Test a source-owned revision for the grouping rules as well as a data revision. If a field can change without an observable rule-version change, mark that shortcut unsafe. Recheck permissions at dereference. Record why each stop, read, refresh or abstention occurred without writing source rows into shared reports.

## Test

Reproduce the 35 early stops and 46 expansions on the original 81 cases, then the 72 erroneous early stops on the 216 moves using the unchanged historical control. Challenge the new policy with invisible location moves, zero units, new zones, out-of-range values, repeated cursors, mixed snapshots, contradictory tool responses and an unavailable fallback. Exercise direct and proxied stdio paths. Require zero erroneous verified claims and no lost accepted work versus the plain summary before evaluating efficiency. A safe fallback that spends more is a valid negative result.

~~~sh
python3 -m pytest -q -rs tests/test_lab_expansion.py
python3 -m benchmark.lab expansion --run-root "$LAB_RUN"
~~~

## Write back

Write `$LAB_RUN/03-expansion/summary.json` and `$LAB_RUN/03-expansion/EVIDENCE.md`. Include a stop/expand confusion table, breakdown of additional calls and wire bytes, stale-handle dispositions, unsupported claims, unresolved assignments and exact break-even assumptions. Proceed to [Stage 04](04-freshness.md) with `python3 -m benchmark.lab freshness --run-root "$LAB_RUN"`.
