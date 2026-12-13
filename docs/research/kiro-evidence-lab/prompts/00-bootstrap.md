# 00 · Establish the reproducible workspace

Work at the repository root under the [shared contract](../README.md). Build the next lab in a new local branch. Confirm the checkout contains the published paper, inspect git status and preserve all operator work. Record versions from local tools only. Use the operator's declared model and surface when observed. Do not probe Kiro, read credentials or change configuration. Do not edit the sibling ACP_test repository.

## Build

1. Follow [the reproduction recipe](../REPRODUCE.md). Inspect the protocol and the actual raw artifacts under the ignored root. Check the published study before adding new evidence modules. For missing pins diagnose the exact object and record the reproduction gap. Never fabricate an input. Keep the original scripts, grades, expectations and reference hashes intact.
2. Create a separate package `benchmark/lab/` with a module entry point, argparse commands and an explicit registry. Add `bootstrap --run-root PATH` now. Add the other commands with each implementation. Reuse the semantic JSON and binding helpers where correct. Do not add arbitrary imports or shell evaluation from plans. Keep lab source separate from the paper's measured source hashes.
3. Implement a strict reader/writer for [summary.schema.json](../summary.schema.json) using explicit standard-library field checks. Reject duplicate keys, non-finite values, boolean counts, unsafe paths and digest mismatches. Validate statuses, failures no greater than attempts and full run-ID syntax. Preserve separate labeled subcohorts. Write a versioned manifest covering Git revision, pinned objects, authorized fixtures, tool versions, plan digest, stage dependencies and actual environment availability. Require clean measured code. Store relative paths and digests only. Add command and output hashes to private records.
4. Require a private run root and trusted completion records outside the mutable bundle. Reject missing, symlinked or replaced files and unsafe parent access. Write atomically. Resume a completed identical stage only after full verification, without redispatch. If an interrupted attempt might have executed, preserve it as uncertain. Refuse mismatched scope or revisions. Document how a new run can reuse an independently reverified immutable predecessor without copying stale scores.

## Test

Use temporary trees and fake executables. Cover missing pins, changed fixture bytes, different Python versions, valid clean resume, interrupted and repeated invocations, coordinated summary and hash edits, a swapped ledger and a maliciously linked destination. Ensure zero-budget tests never start a model. Keep the user's workspace unchanged.

~~~sh
python3 -m pytest -q -rs tests/test_lab_bootstrap.py
python3 -m benchmark.lab bootstrap --run-root "$LAB_RUN"
~~~

## Write back

Write `$LAB_RUN/00-bootstrap/summary.json` and `$LAB_RUN/00-bootstrap/EVIDENCE.md`. Include a per-study reproduction table, differences from the PDF, negative controls, dependency reasons and the next command `python3 -m benchmark.lab oracle --run-root "$LAB_RUN"`. A successful setup is never evidence of an agent improvement. Continue with [Stage 01](01-oracle.md).
