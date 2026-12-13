# benchmark.lab

Offline implementation of the [Kiro evidence lab](../../docs/research/kiro-evidence-lab/README.md) stages. Runtime code is standard-library Python 3.11+. The paper's measured sources in `benchmark/evidence/` and `tests/review/` are never edited from here, so the published `paper.json` digests stay valid.

## Layout

| Module | Role |
|---|---|
| `canonical.py` | Strict JSON reader (duplicate keys, non-finite numbers, BOM and invalid UTF-8 refused), deterministic writer, digests, path checks |
| `summary.py` | Strict reader and writer for `summary.schema.json` plus lab rules for counts, missing reasons and paths |
| `runroot.py` | Private run roots, anchored atomic writes, bundle listing, journal and completion records |
| `stage.py` | Shared execution: clean measured code, upstream verification, attempt journal, resume and the zero-budget dispatch guard |
| `registry.py` | Explicit command registry. Plans are data and are never imported or executed |
| `bootstrap.py` | Stage 00 |

## Run roots and trusted records

A run lives at `.kiro-validation/lab/<run-id>/` and must be private (mode 0700), owned by the current user, free of links and ignored by Git. Each stage writes `<NN-stage>/summary.json`, `EVIDENCE.md`, `checksums.json`, a private `private/ledger.jsonl` and `private/commands.jsonl`, plus stage files. The completion record and attempt journal live outside the run in `.kiro-validation/lab-records/<run-id>/`. Records hold the digest of every bundle file, the measured source digests, the Python version and the revision.

- A completed stage is never re-executed under the same run ID. Invoking it again verifies the bundle against the record and returns without redispatch, or refuses.
- A start without a finish is preserved as `<NN-stage>.attempt-NNN-uncertain` and counted as a failure. A `FAIL` attempt is preserved as `<NN-stage>.attempt-NNN-fail` and may be retried. Both count in `attempts` and `failures`.
- Resume identity requires identical measured bytes, the same Python version and a completed revision that is an ancestor of the checkout.
- A stage refuses to start with uncommitted measured code or an upstream stage that does not verify.

## Reusing a verified predecessor

A new run never copies an earlier run's scores. To build on an immutable earlier result:

1. Verify it in place with `python3 -m benchmark.lab verify --run-root .kiro-validation/lab/<old-id> --stage <NN-stage>`.
2. In the new run, cite the old run ID, stage and the SHA-256 of its completion record as a predecessor reference in that stage's metrics and plan.
3. Recompute every score that the new run reports. A predecessor reference is provenance, not evidence for the new run.

If a measured dependency changed, verification refuses and the affected stage and its descendants must run under a new run ID.

## Trust boundary

The checks assume a trusted checkout, exclusive execution and private records. They detect later edits, swapped files, links and replayed bundles from other runs. They do not authenticate a user or host, and a writer who can edit both the run and `.kiro-validation/lab-records/` can forge both ends.
