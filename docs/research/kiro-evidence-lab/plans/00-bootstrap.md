# Plan 00 · Bootstrap and evidence refusal

Study ID `lab-00-bootstrap-v1`. Frozen before the `benchmark.lab` bootstrap code exists. Governs [Stage 00](../prompts/00-bootstrap.md) under the [shared contract](../README.md).

## Prior knowledge

The paper results in [paper.json](../paper/paper.json) were known. Before this plan, the implementing session ran the [reproduction recipe](../REPRODUCE.md) once at 1eac7bc in a private root. The first attempt stopped at a shell syntax error caused by the session's own block extraction (preserved privately as attempt 1). The second attempt exited 0 with an empty publication diff, 244 passed and 2 skipped tests, and a refused tamper matrix of 12/12. Those observations motivate nothing below except the environment notes. The 111 PDF quantities were transcribed from `evidence.tex` Tables 1 to 5 and Figure 2 and compared once with the committed `paper.json` before freezing, with zero transcription differences. H1 therefore tests the recomputation, not the transcription. All cases below are self-authored by the implementing Kiro session, which can read all of them. There is no unseen family for this stage.

## Hypotheses

- H1 replay. Recomputing `tests/review/paper.py` in a separate process under `PYTHONHASHSEED` 0 and 739 gives bytes identical to the committed `paper.json`, and each of the frozen PDF quantities below matches the recomputed value.
- H2 summary refusal. The strict summary reader refuses every registered malformed summary and accepts the valid control.
- H3 bundle refusal. Verification against a completion record kept outside the bundle refuses every registered bundle mutation and accepts the untouched bundle. Resume identity refuses a changed measured file and a different Python version.
- H4 zero budget. With `LIVE_BUDGET_CREDITS=0`, a request to start a Kiro or model executable is refused before any process starts.

## Arms

- Treatment. `benchmark/lab/summary.py` strict reader and `benchmark/lab/stage.py` record verification.
- Strong simple baseline for H2. Plain `json.loads`, presence of the 13 required keys and membership of `status` in the five statuses.
- Strong simple baseline for H3. Recompute the bundle's own `checksums.json` and accept when every listed file matches, reading through links.

## Metrics, floor and decision

Primary metric: registered mutations refused by the treatment, with exact denominators. Quality floor: zero refused valid controls, zero accepted mutations, byte-identical replay under both seeds and 111/111 PDF quantities equal. Decision: `PASS` only if H1 to H4 all meet the floor. `FAIL` if a control is broken, a fixture or pinned blob differs, or replay differs. `NOT RUN` if a pinned commit or the sibling checkout is unavailable, naming the missing object. The baseline counts are descriptive. If the baseline refuses every mutation the mutation set is not discriminating, which is recorded as a limitation and does not change the decision. No tie rule is needed because no arm is ranked.

## Assignments, exclusions, uncertainty and stopping

Every registered case runs exactly once per stage attempt. Nothing is sampled or excluded. An exception inside a check counts as a failed control. Results are deterministic, so no interval is reported. The stage stops after one complete attempt. Retries are counted in `attempts` and `failures`. The PDF page count uses a standard-library parse of the committed PDF. If that parse cannot find the page tree the value is null with a missing reason. Poppler rendering is outside the decision.

## Frozen parameters

```json
{
  "study_id": "lab-00-bootstrap-v1",
  "hash_seeds": ["0", "739"],
  "expected_pdf_pages": 8,
  "summary_mutations": [
    "duplicate_key", "nan_metric", "overflow_infinity", "boolean_attempts",
    "boolean_schema_version", "failures_exceed_attempts", "run_id_trailing_newline",
    "run_id_uppercase", "unknown_status", "unsafe_input_parent", "unsafe_input_absolute",
    "input_digest_mismatch", "null_metric_without_reason", "reason_for_measured_zero",
    "unknown_property", "absolute_path_leak", "short_revision", "unknown_evidence_type",
    "boolean_metric_count", "fail_without_failure"
  ],
  "bundle_mutations": [
    "coordinated_summary_and_checksums", "swapped_ledger_rehashed", "swapped_ledger_plain",
    "deleted_file_rehashed", "extra_file", "summary_symlink", "stage_directory_symlink",
    "replayed_other_run"
  ],
  "resume_mutations": ["measured_file_changed", "python_version_changed"],
  "pdf_claims": {
    "warehouse.views.first-two.views": 9, "warehouse.views.first-two.conflicts": 9,
    "warehouse.views.first-two.best_correct": 9, "warehouse.views.first-two.certain": 0,
    "warehouse.views.availability.views": 2, "warehouse.views.availability.conflicts": 1,
    "warehouse.views.availability.best_correct": 5, "warehouse.views.availability.certain": 1,
    "warehouse.views.contributors.views": 16, "warehouse.views.contributors.conflicts": 15,
    "warehouse.views.contributors.best_correct": 25, "warehouse.views.contributors.certain": 1,
    "warehouse.views.total.views": 9, "warehouse.views.total.conflicts": 7,
    "warehouse.views.total.best_correct": 16, "warehouse.views.total.certain": 2,
    "warehouse.views.per-zone.views": 25, "warehouse.views.per-zone.conflicts": 16,
    "warehouse.views.per-zone.best_correct": 36, "warehouse.views.per-zone.certain": 16,
    "warehouse.views.count-total.views": 15, "warehouse.views.count-total.conflicts": 12,
    "warehouse.views.count-total.best_correct": 23, "warehouse.views.count-total.certain": 3,
    "warehouse.views.ids-total.views": 48, "warehouse.views.ids-total.conflicts": 15,
    "warehouse.views.ids-total.best_correct": 63, "warehouse.views.ids-total.certain": 35,
    "warehouse.views.over-cap.views": 32, "warehouse.views.over-cap.conflicts": 1,
    "warehouse.views.over-cap.best_correct": 37, "warehouse.views.over-cap.certain": 33,
    "warehouse.views.domain-summary.views": 64, "warehouse.views.domain-summary.conflicts": 0,
    "warehouse.views.domain-summary.best_correct": 81, "warehouse.views.domain-summary.certain": 81,
    "warehouse.views.with-count.views": 64, "warehouse.views.with-count.conflicts": 0,
    "warehouse.views.with-count.best_correct": 81, "warehouse.views.with-count.certain": 81,
    "warehouse.views.raw.views": 81, "warehouse.views.raw.conflicts": 0,
    "warehouse.views.raw.best_correct": 81, "warehouse.views.raw.certain": 81,
    "warehouse.states": 81, "warehouse.subsets": 64, "warehouse.sufficient": 24,
    "warehouse.selected": ["east", "ids", "west"],
    "warehouse.arms.plain.correct": 81, "warehouse.arms.plain.calls": 81, "warehouse.arms.plain.bytes": 3701,
    "warehouse.arms.compiled.correct": 81, "warehouse.arms.compiled.calls": 81, "warehouse.arms.compiled.bytes": 3052,
    "warehouse.arms.selective.correct": 81, "warehouse.arms.selective.calls": 127, "warehouse.arms.selective.bytes": 2864,
    "warehouse.combined_limits.states": 297, "warehouse.combined_limits.views": 152,
    "warehouse.combined_limits.conflicts": 0,
    "transfer.plain.correct": 216, "transfer.compiled.correct": 216, "transfer.selective.correct": 144,
    "transfer.selective.calls": 360, "transfer.selective.early": 72, "transfer.selective.early_errors": 72,
    "imports.local.edge_count.distinct_views": 7, "imports.local.edge_count.ambiguous_views": 5,
    "imports.local.edge_count.optimal_correct": 28, "imports.local.edge_count.forced": 2,
    "imports.local.direct_importers.distinct_views": 8, "imports.local.direct_importers.ambiguous_views": 4,
    "imports.local.direct_importers.optimal_correct": 49, "imports.local.direct_importers.forced": 32,
    "imports.local.graph.distinct_views": 64, "imports.local.graph.ambiguous_views": 0,
    "imports.local.graph.optimal_correct": 64, "imports.local.graph.forced": 64,
    "imports.local.dependents.distinct_views": 8, "imports.local.dependents.ambiguous_views": 0,
    "imports.local.dependents.optimal_correct": 64, "imports.local.dependents.forced": 64,
    "imports.ast_agreement": 64, "imports.graphs": 64,
    "imports.routes.direct.calls.valid.matched": 256, "imports.routes.direct.calls.tool_error.matched": 256,
    "imports.routes.direct.calls.text_conflict.matched": 256,
    "imports.routes.proxy.calls.valid.matched": 256, "imports.routes.proxy.calls.tool_error.matched": 256,
    "imports.routes.proxy.calls.text_conflict.matched": 256,
    "freshness.original.arms.summary.images": 2688, "freshness.original.arms.revision.images": 2520,
    "freshness.original.arms.membership.images": 2739, "freshness.original.arms.adaptive.images": 2235,
    "freshness.original.arms.summary.correct": 48, "freshness.original.arms.revision.correct": 48,
    "freshness.original.arms.membership.correct": 48, "freshness.original.arms.adaptive.correct": 48,
    "freshness.new.arms.summary.images": 9072, "freshness.new.arms.revision.images": 8568,
    "freshness.new.arms.membership.images": 8862, "freshness.new.arms.adaptive.images": 8322,
    "freshness.new.arms.summary.correct": 54, "freshness.new.arms.revision.correct": 54,
    "freshness.new.arms.membership.correct": 54, "freshness.new.arms.adaptive.correct": 54,
    "freshness.new.arms.summary.above_scan": 0, "freshness.new.arms.revision.above_scan": 0,
    "freshness.new.arms.membership.above_scan": 27, "freshness.new.arms.adaptive.above_scan": 6,
    "freshness.new.arms.adaptive.changed": 36
  }
}
```
