# 10 · Can executable requirements detect interaction defects?

## Build

Work from the repository root. Keep the lab offline, with live budget zero. Verify input digests and commit a local preregistration under `docs/research/kiro-evidence-lab/plans/` before any comparison. Use standard-library runtime code and pytest.

Follow the [shared contract](../README.md). Add `benchmark/lab/specs.py`, the `specs` command and `tests/test_lab_specs.py`. Read the lab oracle and claim schemas, [Kiro Feature Specs](https://kiro.dev/docs/specs/feature-specs/), [Analyze Requirements](https://kiro.dev/docs/specs/analyze-requirements/) and [Correctness](https://kiro.dev/docs/specs/correctness/). Work on local synthetic copies of requirements.md, design.md and tasks.md. Record native IDE analysis and property generation as separate later comparators.

Test whether explicit interaction checks reject otherwise surviving defects without rejecting independent correct implementations. Freeze public rules, reviewer-approved relations, mutant families, test budget, quality floor and split before comparison. Keep hidden cases and mutant labels outside the compiler input. Do not tune tests after inspecting holdout survivors.

1. Implement a small, versioned subset of EARS. Recognize numbered requirements with explicit WHEN or IF conditions and SHALL outcomes. Retain exact file, line, source digest and rule ID. Map domain terms to a finite registry of typed predicates, generators, units and assertions. Emit a diagnostic for unsupported prose, unknown terms, conflicting rules, unresolved references, duplicate IDs or missing units. Do not evaluate embedded code. Require human confirmation for ambiguous interpretations.
2. Compile a machine-readable obligation graph. Link each requirement to its design and task references, observable interface, example, boundary and invariant. Represent pair dependencies explicitly. Generate runnable tests from the registry. Keep the expected answers with an independently implemented oracle. A generated assertion derived from the implementation under test cannot grade it.
3. Build the same-budget controls of public examples alone and single-rule boundary and metamorphic tests. Compare with interaction tests selected from the graph. Record unique cases and actual executions. Add a shuffled-edge control. Surface untested edges at budget exhaustion. Export only the authorized public graph and source references for Stage 12.
4. For inclusive dates and per-aircraft attribution, move a CC4 job exactly onto an endpoint and verify its group count, hours and ID as well as the total. Then transfer equal hours between groups while preserving total hours. Seed a mutant that loses group attribution only on the endpoint. Add a second family where pagination and deduplication interact across a page seam. Include an independently written equivalent implementation, a behavior-preserving refactor and a deliberately ambiguous rule requiring clarification.

## Test and write back

Require a strict increase in interaction defects detected over both simple controls at equal executions, with zero new correct-program rejections and zero silent omissions of required rules. Report an unresolved edge as a missed check.

Assert single-rule checks pass on at least one deliberately composed defect and that the combination supplies a reproducible witness. Include positive controls caught by every suite, a malformed spec, stale source digest, duplicate test IDs and an intentionally surviving mutant. Distinguish a behavioral disagreement from a compiler crash or timeout. Freeze adjudication for equivalent or invalid mutants before scoring. Retain all assigned cases and report uncertain equivalence separately.

```sh
python3 -m pytest -q -rs tests/test_lab_specs.py
python3 -m benchmark.lab specs --run-root "$LAB_RUN"
```

Write `$LAB_RUN/10-specs/summary.json` and `$LAB_RUN/10-specs/EVIDENCE.md` using the shared schema with links to the graph, test bundle and restricted evaluator ledger. Give the paired difference in detected interaction mutants per assigned interaction mutant, correct-program false rejections, unresolved rules, edge coverage, executions and surviving witnesses. Show results separately by family and split. A shorter suite that misses a required behavior loses the quality comparison. Record the digest Stage 12 should consume, limitations, commands and tests. Keep generated public test coverage separate from private patch acceptance.

Record inputs, digests, decisions, limitations and the next command `python3 -m benchmark.lab context --run-root "$LAB_RUN"` for [Stage 11](11-context.md). Label live work `NOT RUN` with missing prerequisites. Keep local records private. Only `python3 -m benchmark.evidence publish` may publish supported results. Any additional live comparison requires a separate plan beyond the default Stage 13 rehearsal.
