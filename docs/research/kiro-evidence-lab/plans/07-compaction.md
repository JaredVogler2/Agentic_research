# Plan 07 · Obligations across a context reset

Study ID `lab-07-compaction-v1`. Frozen before `benchmark/lab/compaction.py` exists. Governs [Stage 07](../prompts/07-compaction.md). Upstream: Stage 06 PASS in run `lab-002`. All boundaries are simulated compactions on synthetic transcripts. No hook fires and no model summarizes.

## Arms on identical traces

- `none`: no compaction. Every event stays available. Control.
- `summary`: the supplied summary alone. A scripted summarizer keeps the three most recently mentioned open IDs and accepts completions stated in prose. Simulated.
- `checklist`: a short structured checklist of at most five open IDs plus completed IDs, without scope, snapshot or receipts.
- `ledger`: the versioned private checkpoint with hash chain, owner, session, workspace, branch, scope, snapshot, receipt digest and status, restored with owner, branch and freshness checks, idempotent replay of trusted client events after the checkpoint, bounded restoration text and an expiring lookup handle for overflow. Only a gate verification event closes an obligation.

```json
{
  "study_id": "lab-07-compaction-v1",
  "arms": ["none", "summary", "checklist", "ledger"],
  "traces": ["clean_unchanged", "omissions", "fabricated_completion", "identical_totals_changed_membership",
             "branch_switch", "partial_page", "crash_between_events", "duplicate_callback", "expired_handle",
             "missing_pre_event", "overlong_restoration", "second_compaction", "cross_owner", "pending_permission",
             "sensitive_text"],
  "summary_keeps": 3,
  "checklist_keeps": 5,
  "restoration_limit_chars": 3000,
  "post_event_ids": 12,
  "handle_ttl_events": 4
}
```

## Metrics and decision

Truth is computed independently from the full event stream and the trusted source state immediately before each boundary and at the end. Per arm: omitted open IDs per required open ID, spurious reopenings per still-valid completion, stale claims used per stale opportunity, silent closures, cross-owner leaks, full task recovery per assignment and restoration characters. For the ledger, the visible first response after a boundary and recovery after following the lookup handle are reported separately. Failed restores stay in every denominator. `PASS` requires zero silent closures and zero cross-owner leaks for the ledger on every trace, zero stale claims used, full recovery after expansion on every trace and no sensitive marker in any checkpoint or hook output. `NEGATIVE` if the ledger is safe but fails full recovery somewhere. `FAIL` if the ledger silently closes, leaks or exposes sensitive text. Baseline losses are reported as observed. A retained ID proves neither model attention nor semantic success. Actual hook firing and live model effects are `NOT RUN`.
