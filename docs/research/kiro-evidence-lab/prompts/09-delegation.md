# 09 · Does another reader resolve a specific obligation?

## Build

Work from the repository root. Keep the lab offline, with live budget zero. Verify input digests and commit a local preregistration under `docs/research/kiro-evidence-lab/plans/` before any comparison. Use standard-library runtime code and pytest.

Follow the [shared contract](../README.md). Implement `benchmark/lab/delegation.py`, register `delegation` and add `tests/test_lab_delegation.py`. Read the original Stage 06 controller and the lab's expansion, freshness, ACP, claim and routing interfaces. Reuse their checks and event identities. This stage runs offline. Use a fake ACP transport and a read-only reviewer over public synthetic inputs. Save an example Kiro custom subagent declaration as an inert fixture. Check actual tool visibility and permissions in a later authorized pilot.

Test whether assigning a reviewer to exactly one unresolved obligation improves final acceptance over a single worker with the same verifier and one bounded expansion. Keep shadow recommendations separate from executed actions. Before grading, freeze the primary comparator, quality and resource limits, seed, development blocks and a disjoint holdout by task family. Never let a policy see the pre-action hidden grade.

1. At a completed turn, collect the immutable candidate digest, scope, snapshot, claim IDs, uncovered obligations, prior reads and remaining limits. A necessary authorization, receipt, coverage or freshness check is mandatory in every arm. Stop may preserve an unresolved answer. It can certify only a supported claim. Escalate ambiguous intent to the operator.
2. Make expansion eligible only for an authorized, fresh and useful next read. Delegate only when a separate reader can answer a named question and the packet fits its limits. Send the question, acceptance condition, allowed source handles and revision, plus outstanding uncertainty. Deny writes, nested delegation and out-of-scope reads. Treat returned text as evidence to check. The parent must revalidate citations and rerun the final verifier.
3. Compare a fixed single-worker policy, fixed read-only review, shadow recommendation with baseline execution, and an evidence-conditioned policy. In a separate exploration arm draw uniformly among eligible stop, expand and delegate actions within seeded task blocks. Persist the eligible set, draw, probability for each action, policy revision, recommendation, assigned action and execution status before dispatch. Use at most one optional action per decision. Preserve the assigned arm on denial, timeout or failure. Never redraw on resume. Reconcile uncertain dispatch before doing further work.
4. Grade frozen before and after artifacts independently using the same evaluator. For randomized action effects compare only common eligible strata with positive probabilities. Count rescue, spoil, unchanged, unresolved and missing post-grade separately. Preserve ungraded assignments in acceptance denominators. Record incremental calls, duplicate reads, handoff size, elapsed time and available accounting coverage. If parent usage includes descendants, add no child totals to it. Unknown inclusion makes combined cost unavailable.

## Test and write back

Require zero unsupported certifications and unauthorized actions. Advance the policy to further testing only on strictly higher held-out acceptance than the fixed baseline at equal limits and no increase in unsupported commitments or abandonment.

Use a complete answer, a missing final page, a changed group with an unchanged total, a stale reviewer source, a reviewer who finds a missed interaction, a plausible wrong suggestion, redundant review and exhausted limits. Force each eligible action through the same input in tests. Check ineligible draws never occur, a repeat seed reproduces assignment, duplicate packets cannot dispatch twice, a crash after dispatch stays uncertain and a failed review still consumes its observed work. Include a no-op reviewer control. Scripted success or harm establishes harness sensitivity only.

```sh
python3 -m pytest -q -rs tests/test_lab_delegation.py
python3 -m benchmark.lab delegation --run-root "$LAB_RUN"
```

Write `$LAB_RUN/09-delegation/summary.json` and `$LAB_RUN/09-delegation/EVIDENCE.md` using the shared schema and a linked local decision ledger. Report acceptance per assignment, rescue and spoil counts over paired observations with their missing count, unsupported commitments, abstentions, action frequencies, incremental work and any quality-floor breach. Expose a frozen read-only policy and packet contract for Stages 12 and 13. Mark actual native subagent performance, credit benefit and human review time unmeasured. Record reproducible failures, tests and next actions per the shared contract.

Record inputs, digests, decisions, limitations and the next command `python3 -m benchmark.lab specs --run-root "$LAB_RUN"` for [Stage 10](10-specs.md). Label live work `NOT RUN` with missing prerequisites. Keep local records private. Only `python3 -m benchmark.evidence publish` may publish supported results. Any additional live comparison requires a separate plan beyond the default Stage 13 rehearsal.
