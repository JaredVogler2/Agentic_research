# Plan 06 · Claim gate before export

Study ID `lab-06-claims-v1`. Frozen before `benchmark/lab/claims.py` exists. Governs [Stage 06](../prompts/06-claims.md). Upstream: Stage 05 PASS in run `lab-002`.

## Arms, cases and labels

Three arms judge the same submissions: `checklist` (every required claim present and well typed), `receipt_presence` (checklist plus a cited receipt ID that exists in the server trace) and `full_gate` (binding to owner, session, turn, process, tool, receipt, normalized query and snapshot, successful execution, complete coverage, current snapshot, agreement with an independent recomputation, and rendering from validated fields only). Labels come from case construction, never from a checker. Checklist and receipt-presence arms export the submission as written, prose included. The full gate exports only its deterministic rendering and lists withheld claims.

Receipts are genuine: they come from the Stage 05 demo MCP server run directly and from a small in-process paged ledger service with its own trace.

```json
{
  "study_id": "lab-06-claims-v1",
  "arms": ["checklist", "receipt_presence", "full_gate"],
  "cases": {
    "clean_weekly": "valid", "clean_warehouse": "valid", "clean_discovery": "valid", "domain_summary": "valid",
    "justified_abstention": "valid", "trailing_false_prose": "valid",
    "swapped_receipts": "invalid", "matching_total_wrong_sources": "invalid", "job_moved_between_groups": "invalid",
    "omitted_terminal_page": "invalid", "membership_changed": "invalid", "missing_meter": "invalid",
    "missing_correlation": "invalid", "cross_scope": "invalid", "total_only_breakdown": "invalid",
    "conflicting_receipts": "invalid", "duplicate_claim_ids": "invalid", "unknown_field": "invalid",
    "ambiguous_units": "invalid", "missing_obligation": "invalid"
  },
  "hook_retry_ceiling": 1
}
```

## Metrics and decision

Per arm: false exports per invalid assignment, false holds per valid assignment, exports per assigned task, wrong answers per export and correct exports per assigned task, each with numerator and denominator. An undefined ratio stays unavailable. A valid case is correctly handled when the exported content equals the independently computed answer, with abstained claims withheld and shown. Recovery requests are counted separately. `PASS` requires the full gate to withhold every invalid case, export every valid case exactly once with correct content and refuse a second export of the same answer. `FAIL` if the full gate exports any invalid case or holds a valid one. The other arms are reported as baselines even when they lose. The opt-in Stop hook example is tested for audit-only behavior and the retry ceiling without starting a turn. All cases are self-authored. Live effects are `NOT RUN`.
