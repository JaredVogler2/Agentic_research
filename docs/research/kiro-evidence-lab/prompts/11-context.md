# 11 · What does one resource add to an agent session?

## Build

Work from the repository root. Keep the lab offline, with live budget zero. Verify input digests and commit a local preregistration under `docs/research/kiro-evidence-lab/plans/` before any comparison. Use standard-library runtime code and pytest.

Follow the [shared contract](../README.md). Implement `benchmark/lab/context.py`, register `context` and add `tests/test_lab_context.py`. Read the repository's static context auditor, configuration manifest and the lab compaction, routing and spec outputs. Use a synthetic workspace containing copies of public resources. Never edit global settings or remove an active safety control. Work offline and export a plan for Stage 13.

Test whether replacing a broad file glob with a task-specific list yields a smaller exposure while preserving behavior. Preregister the primary baseline, measurement boundary, task blocks, omission order, safety invariants, quality floor and tie rule. Separate inventory, expected inclusion, observed loading and observed model usage.

1. Build a graph from custom agent references, steering inclusion modes, matching paths, skill metadata and bodies, Power resources and deferred MCP definitions. Track ordered occurrences, content digests and reasons for inclusion. Model each supported surface explicitly. Leave automatic selection and undocumented deduplication unknown. Report occurrence totals and distinct-content totals separately. Measure UTF-8 bytes and Unicode characters independently. Never derive tokens or credits.
2. Prepare the unchanged configuration, a simple hand-scoped role, each single optional resource omission and the proposed minimal set selected on development tasks. Anchor all variants to identical snapshots, tool permissions, model settings and user input. Preserve invariant instructions, authorization, hooks and required task context. Check duplicate content via two paths, resources that include one another and a pair whose joint omission loses a rule even though each single omission passes. Refuse unsupported references or access outside the fixture root.
3. Build tasks with obligatory behaviors from Stage 10. Include a file match and near miss, explicit skill invocation, a deferred tool, a conflicting instruction and an obligation still open after compaction. Test each rule with a violating output and a valid alternative. An inert synthetic rule deliberately stripped from all copies should fail its positive task. A comment-only change should preserve behavior. A scripted reader can test the loading model and grading code only.
4. For each pair measure the change from the unchanged configuration at session start, first relevant action and completion. Record the same measures against the hand-scoped baseline. Count delayed reloads, repeat reads, output correctness, newly missed obligations, timeout and unresolved status. Distinguish a zero change from an unobserved event. Preserve a case where delayed loading costs more work. Freeze the proposed set before the held-out family.

## Test and write back

Require strictly fewer bytes at the preregistered boundary than both baselines, no new behavior failures and zero safety regressions. Label expected inclusion separately from measured payloads.

For later live pairs, randomize fresh session order within task and surface. Capture actual load traces where available, matching context percentages at comparable turn boundaries and attributed usage separately. A percentage may lag after compaction. Avoid extra measurement prompts or charge them symmetrically. Keep a missing load trace unknown. A smaller inventory alone cannot justify removal.

```sh
python3 -m pytest -q -rs tests/test_lab_context.py
python3 -m benchmark.lab context --run-root "$LAB_RUN"
```

Write `$LAB_RUN/11-context/summary.json` and `$LAB_RUN/11-context/EVIDENCE.md` using the shared schema with links to the local graph, inclusion matrix, configuration diffs and paired outcomes. Show denominators, omitted resource IDs, marginal sizes by boundary, interaction failures and unsupported surface features. Reject a candidate with a new safety failure, missed required behavior or failed control. Keep recommendations provisional until live omission tests. Record commands and hand Stage 13 the immutable variant digests.

Record inputs, digests, decisions, limitations and the next command `python3 -m benchmark.lab handoff --run-root "$LAB_RUN"` for [Stage 12](12-handoff.md). Label live work `NOT RUN` with missing prerequisites. Keep local records private. Only `python3 -m benchmark.evidence publish` may publish supported results. Any additional live comparison requires a separate plan beyond the default Stage 13 rehearsal.
