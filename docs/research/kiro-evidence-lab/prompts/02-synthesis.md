# 02 · Compile and test compact MCP results

Read [the contract](../README.md), [the baseline protocol](../PROTOCOL.md), Stage 01's public contracts, `benchmark/evidence/synthesis.py` and `tests/review/limits.py`. The current field screen is an offline prototype. Build an actual adapter for new task contracts under `benchmark/lab/synthesis.py`.

## Build

1. Commit the plan before implementation. Include full authorized rows, the best plain domain summary, positional truncation and a compiled response. Fix the candidate vocabulary, constraints, workload weights, field and search budget, deterministic tie rule, exact byte boundary, held-out split and quality floor. Use the same semantic claims for each. Never expose held-out inputs to the optimizer.
2. Compute fields from authorized source records with a separate implementation from the grader. Reject queries or claims outside the declared scope. Require permissions, snapshot and coverage independently of the optimized payload. Never trade away required metadata. Record any preconditions such as stable group assignments or positive values explicitly.
3. Enumerate bounded subsets on development states. Find equal-view collisions, keep one concrete witness per mixed class and calculate the attainable accuracy and safe stopping coverage. For larger vocabularies add a separately scored bounded search that chooses fields separating the most unresolved pairs per added byte. Preserve exhaustive search on small controls. Report truncation of the search and never describe a heuristic result as globally minimal.
4. Emit a versioned JSON Schema, a deterministic projection, a typed decoder, required assumptions, counterexample tests and an expiry rule bound to contract, authorization, source schema and version. Use a fixed expression registry, never eval generated code. Reject a decoder that cannot reconstruct every required field independently of a table of known answers. Return an explicit unsupported result when no candidate passes.
5. Register local MCP tools on an isolated stdio test server with discovery and matching text and structured output. Compare direct and proxied paths. Keep policy-critical metadata outside any lossy text cap. Test wire sizes with all wrappers and count setup calls separately.

## Test

Verify all 64 public warehouse subsets and independently replay the 81 source states. Require 24 sufficient subsets and the original minimum under the original encoding. Verify both the collision under import masks 1 and 9 and the exact reverse-dependency control. Then test the new frozen families with shuffled keys, omitted fields, absent versus zero groups, renamed columns, stale certificates, failed tools and contradictory text. Reject all invalid claims. Report total compact body bytes, complete wire bytes, round trips and accepted assignments. Advance only on zero lost correctness against the summary and strictly lower preregistered work on a fresh family.

~~~sh
python3 -m pytest -q -rs tests/test_lab_synthesis.py
python3 -m benchmark.lab synthesis --run-root "$LAB_RUN"
~~~

## Write back

Write `$LAB_RUN/02-synthesis/summary.json` and `$LAB_RUN/02-synthesis/EVIDENCE.md`, local decoder artifacts, schema and certificate digests and negative witnesses. Identify what the compiler cannot guarantee. Proceed to [Stage 03](03-expansion.md) with `python3 -m benchmark.lab expansion --run-root "$LAB_RUN"`.
