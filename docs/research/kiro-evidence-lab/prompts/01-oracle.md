# 01 · Freeze independent tasks and semantic checks

Read [the contract](../README.md), the bootstrap record, `benchmark/evidence/{oracle,verify,view_audit,synthesis}.py`, the public files in `tests/review/` and [the paper](../paper/evidence.tex). Design the fresh evaluation before the next compiler sees any input. Use Python 3.11+ and local synthetic data only.

## Build

1. Commit a study plan and machine-readable answer contracts including authorized query scope, required fields, grouping, identity, deterministic serialization, units, invalid inputs, freshness and coverage. Make a separate local grader interface with no answer keys in public prompts. A second maintainer must control any genuinely independent tasks. Otherwise label them self-authored.
2. Retain the warehouse and static import examples as public controls. Create two previously unused families. Suggested examples are work orders crossing inclusive calendar endpoints and dependency impact after file renames with aliasing. Include ties, empty selections, duplicate identity rejection, two groups with the same total, zero-valued contributors, inserted qualifying records, incomplete pages and mixed revisions. Freeze development and withheld partitions by whole transformation family. Reject empty, duplicated or overlapping evaluations.
3. Implement `benchmark/lab/oracle.py` with a typed, versioned oracle registry. Use a separate query implementation such as SQLite and an independent graph method such as enumerating paths. Validate both a straightforward and a differently structured correct implementation. Require specific detected fields for every mutant. Timeouts, missing observations and crashes must remain failures and cannot count as detected mutants.
4. Add a streaming adapter that receives pairs of semantic observations and required answers. Derive equal-view classes, multiplicities, best attainable accuracy, certain-state coverage and witness indices. Cross-check with pair enumeration. Track every input to the reader, including any schema, ordering or metadata that changes the decision. Compare semantic and complete wire views separately. Do not discard an identifier simply to create collisions.

## Test

Mutate predicates, date inclusivity, group allocation, attribution, ordering, continuation, revision and error envelopes independently. Then compose two mutations whose numeric errors cancel. Confirm that both correct alternatives pass, all discriminating invalid cases fail for their preregistered reason and unobservable cases are explicitly identified. Test equal views under reordered object keys and distinct array orders. Keep individual identities private.

~~~sh
python3 -m pytest -q -rs tests/test_lab_oracle.py
python3 -m benchmark.lab oracle --run-root "$LAB_RUN"
~~~

## Write back

Write `$LAB_RUN/01-oracle/summary.json` and `$LAB_RUN/01-oracle/EVIDENCE.md`, an evaluator-only suite manifest and a public development interface. Report per-family valid pass, targeted mutation sensitivity, missing observation counts, overlap checks, oracle agreement and confidence limits of the finite domain. The gate requires both valid alternatives and zero false passes among designated discriminators. Never claim host isolation from Python flags alone. Continue with [Stage 02](02-synthesis.md) and command `python3 -m benchmark.lab synthesis --run-root "$LAB_RUN"`.
