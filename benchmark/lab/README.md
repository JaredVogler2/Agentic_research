# benchmark.lab

Offline implementation of the [Kiro evidence lab](../../docs/research/kiro-evidence-lab/README.md) stages. Runtime code is standard-library Python 3.11+. The lab does not edit the paper's measured sources in `benchmark/evidence/` and `tests/review/`, with one exception the contract required: Stage 14 added `--lab-run-root` to `benchmark/evidence/__main__.py`. `paper.json` is unchanged. Its byte-for-byte comparison now runs in a clean checkout at paper revision b8a67ac, and a separate test checks that the current CLI reproduces every score (see `tests/test_evidence_paper.py` and REPRODUCE.md).

## Layout

| Module | Role |
|---|---|
| `canonical.py` | Strict JSON reader (duplicate keys, non-finite numbers, BOM and invalid UTF-8 refused), deterministic writer, digests, path checks |
| `summary.py` | Strict reader and writer for `summary.schema.json` plus lab rules for counts, missing reasons and paths |
| `runroot.py` | Private run roots, anchored atomic writes, bundle listing, journal and completion records |
| `stage.py` | Shared execution: clean measured code, upstream verification, attempt journal, resume and the zero-budget dispatch guard |
| `registry.py` | Explicit command registry and fixed MCP handlers. Plans are data and are never imported or executed |
| `mcp.py` | Local stdio MCP server with fixed handlers and a client that counts the bytes of every line |
| `bootstrap.py` | Stage 00: paper replay, pins and refusal controls |
| `families.py`, `oracle.py`, `candidates.py` | Stage 01: synthetic families, typed oracles, field-level grader, mutants and view adapter |
| `synthesis.py` | Stage 02: exhaustive sufficient-field synthesis over direct and proxied MCP |
| `expansion.py` | Stage 03: premise-checked conditional expansion with handles |
| `freshness.py` | Stage 04: membership, size-gate and cost-aware reuse against revision refresh |
| `acp.py`, `acp_demo.py`, `scripted_agent.py` | Stage 05: ACP v1 client, reducer, receipt verifier, demo MCP server, scripted agent and gated live adapter |
| `claims.py`, `claim_hook.py` | Stage 06: claim gate bound to fresh, complete, independently checked receipts |
| `compaction.py`, `compaction_hooks.py` | Stage 07: obligation ledger and hash-chained checkpoints across compaction |
| `routing.py` | Stage 08: tool-description catalog experiment and routing event reducer |
| `delegation.py` | Stage 09: stop, expand or delegate decision ledger with revalidated review |
| `specs.py`, `spec_fixture/` | Stage 10: EARS subset, obligation graph and interaction tests |
| `context.py` | Stage 11: context inclusion and omission variants |
| `handoff.py` | Stage 12: portable obligation packet and two scripted receivers |
| `pilot.py`, `pilot_server.py`, `pilot_agent.py` | Stage 13: paired pilot runner with an append-only evidence log, blind grader, meter stop rules and a refusing live gate, plus its MCP server and scripted reader |
| `analysis.py` | Stage 14: reconciliation of every stage at its recorded revision and the rebuilt conclusions |
| `publish.py`, `release.py` | Public row schema, scanner, renderer and reader, plus the staged atomic release behind `python3 -m benchmark.evidence publish --lab-run-root` |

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

To audit a finished run after later commits, use `python3 -m benchmark.lab verify --run-root RUN --recorded`. It checks each stage's measured files and repository inputs at the stage's recorded revision instead of the current tree. The Stage 14 publisher commit changed a Stage 00 measured file, so for `lab-002` the plain `verify` refuses Stage 00 and `--recorded` verifies all 15 stages. Merging or rebasing must keep every recorded revision in history. Use merge commits, never squash or rebase.

## Trust boundary

The checks assume a trusted checkout, exclusive execution and private records. They detect later edits, swapped files, links and replayed bundles from other runs. They do not authenticate a user or host, and a writer who can edit both the run and `.kiro-validation/lab-records/` can forge both ends.
