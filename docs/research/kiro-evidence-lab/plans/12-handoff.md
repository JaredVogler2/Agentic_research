# Plan 12 · Portable obligation packet versus full bundle

Study ID `lab-12-handoff-v1`. Frozen before `benchmark/lab/handoff.py` exists. Governs [Stage 12](../prompts/12-handoff.md). Upstream: Stage 10 PASS in run `lab-002`, whose graph digest the packet binds. Two scripted receivers with different capabilities, `structured` (reads the JSON packet) and `text_only` (reads Markdown only), are each crossed with both formats from a clean copy. A real second agent is `NOT RUN` because `SECOND_AGENT` is empty.

```json
{
  "study_id": "lab-12-handoff-v1",
  "seed": 1212,
  "formats": ["full_bundle", "packet"],
  "receivers": ["structured", "text_only"],
  "families": {"endpoint_attribution": "development", "impacted_modules": "holdout"},
  "recovery_allowance": 1,
  "controls": ["reorder_rename", "deleted_edge", "altered_boundary", "expired_handle"],
  "transport": ["ack_then_wrong_patch", "dropped_response", "failed_launch", "timeout_partial_patch",
                "reviewer_disagreement"],
  "primary": "complete public-interface behavior per assigned task"
}
```

## Decision

Black-box tests at the same public interface grade every patch. A receiver's claim of completion is never accepted without them. `PASS` requires, for this finite replay, no packet-only loss of accepted behavior within either receiver, zero false completions and strictly fewer transmitted bytes for the packet at equal recovery limits. A tie or a missing pair gives no efficiency win and the result is `NEGATIVE`. `FAIL` if a stale or foreign handle, unknown version, dangling dependency, contradictory unit or missing required rule reaches dispatch, or if a control changes the outcome it should not. Packet rejection is reported apart from a valid packet misunderstood by a receiver. Formatting success is reported apart from behavior. Every assigned case stays in the denominator and every retry in the ledger. All material is self-authored.
