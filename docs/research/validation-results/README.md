# Independent review package

This directory publishes a sanitized snapshot of the offline validation so another coding agent can inspect the conclusions without access to local `.kiro-validation/` files.

## Contents

- [Offline validation report](offline-validation-report.md)
- [Compact machine-readable summary](offline-validation-summary.json)
- [Research paper and reproducible failures](../when-can-a-coding-agent-stop-reading.md)
- [Stage prompts](../kiro-validation-prompts/README.md)
- Implementation: `benchmark/evidence/`
- Proxy telemetry changes: `proxy/kiro_mcp_proxy.py`
- Focused tests: `tests/test_evidence_preflight.py` and `tests/proxy/test_proxy.py`

The detailed local traces, receipts, attempts, grades and manifests remain ignored under `.kiro-validation/`. They may include absolute sandbox paths and are regeneration products rather than source. Their SHA-256 values are published in the report and compact summary.

## Reproduce

From the repository root, obtain the pinned `ACP_test` reference files and the pinned baseline proxy/fake source described by Stage 00. Then set:

```sh
export FIXTURES="$PWD/.kiro-validation/sources/ACP_test/reference"
export RUN="$PWD/.kiro-validation/review"
```

Execute the stages in order:

```sh
python3 -m benchmark.evidence preflight --fixtures "$FIXTURES" --out "$RUN/00-preflight"
python3 -m benchmark.evidence replay --fixtures "$FIXTURES" --out "$RUN/01-replay"
python3 -m benchmark.evidence verify --fixtures "$FIXTURES" --out "$RUN/02-verify"
python3 -m benchmark.evidence views --fixtures "$FIXTURES" --out "$RUN/03-views"
python3 -m benchmark.evidence metering --fixtures "$FIXTURES" --out "$RUN/04-metering"
python3 -m benchmark.evidence canary --fixtures "$FIXTURES" --out "$RUN/05-canary"
python3 -m benchmark.evidence controller --fixtures "$FIXTURES" --out "$RUN/06-controller" --run-root "$RUN"
python3 -m benchmark.evidence trial --fixtures "$FIXTURES" --out "$RUN/07-trial"
python3 -m benchmark.evidence report --fixtures "$FIXTURES" --trial-dir "$RUN/07-trial" --out "$RUN/08-report" --run-root "$RUN"
python3 -m benchmark.evidence publish --report-dir "$RUN/08-report" --fixtures "$FIXTURES" --trial-dir "$RUN/07-trial" --run-root "$RUN" --out docs/research/validation-results
python3 -m pytest -q -rs
```

Before preflight, the operator must materialize the frozen proxy and fake upstream under `$PWD/.kiro-validation/sources/Agentic_research`, as specified in `00-preflight.md`.

## Review priorities

Independent agents should attempt to falsify the work rather than confirm the prose:

1. Recompute all four paper failures from the pinned source bytes.
2. Insert malformed and coordinated changes into trial manifests, attempts, grades and summaries. Confirm Stage 08 emits diagnostic-only output.
3. Challenge the SQLite oracle with alternate valid implementations and contract-derived metamorphic cases.
4. Check text/structured MCP equivalence through the direct and proxied wire paths.
5. Exercise partial pages, repeated cursors, failed pages, mixed snapshots, stale handles and selective expansion.
6. Confirm completed-trial resume validates existing evidence and does not redispatch participants.
7. Review the AST-constrained public patch grader. It is a public mock boundary, not host-level sandboxing or a private holdout.
8. Reassess the latest research on context retrieval, harness configuration, caching, delegation, patch acceptance, developer time and cost accounting.
9. Design a genuinely untouched holdout and a live Kiro pilot before making adoption or credit-savings claims.

## Known limitations

- No approved Kiro CLI executable was available in the sandbox.
- Live Kiro, provider, second-agent and confirmatory held-out runs were not performed.
- No Kiro credits, provider charges, cache usage or human minutes were measured.
- Current results use one synthetic aircraft-job fixture and public scripted tasks.
- The exact-view result does not include per-aircraft grouping; callers needing that claim must use the ordinary domain summary or an additional authorized read.
- The participant workspace separation is not a host security boundary.

## Expected reviewer output

A reviewer should return:

- blocking correctness or provenance defects;
- unreproduced measurements;
- claims that exceed the evidence;
- missing research or stronger competing methods;
- proposed held-out task families;
- a live pilot plan with a finite checkpoint budget;
- exact commands and safe evidence for every conclusion.

See the [independent review recipe](../independent-review/README.md) for full setup. Retain the private local execution records under `.kiro-validation/integrity` through publication. A copied bundle by itself is insufficient. Regenerate in a fresh run directory when the index or pinned implementation changes. The local index assumes a trusted operator and exclusive execution.
