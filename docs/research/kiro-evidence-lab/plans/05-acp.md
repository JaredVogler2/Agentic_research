# Plan 05 · ACP client instrument

Study ID `lab-05-acp-v1`. Frozen before `benchmark/lab/acp.py` exists. Governs [Stage 05](../prompts/05-acp.md). This stage builds an instrument, not a treatment comparison. Its question is whether the client distinguishes execution from simulated, forged or partial evidence. The strong simple baseline is the earlier canary rule: accept a turn whose final prose and tool card report the expected values. Its dispositions are recorded next to the instrument's for every scenario.

## Evidence paths

- Direct MCP control: the lab client calls the local demo MCP server directly. Receipts carry that process's `processRunId`.
- Scripted ACP: a separate scripted ACP v1 agent subprocess, engines `v2` and `v3`, attaches the demo server from `session/new` and really invokes it over stdio. It is driven by the real lab ACP client, event reducer and verifier.
- Live Kiro: the same client, reducer and verifier behind an explicit `--live` switch. Live Kiro is `NOT RUN` here. Default and invalid live invocations must never start a process, which a launch sentinel checks.

Fixtures, expected answers, oracle and receipt logs stay outside the agent workspace. Prompts never contain expected values.

## Frozen scenarios and required dispositions

```json
{
  "study_id": "lab-05-acp-v1",
  "turns": ["list_aircraft", "weekly_cc4", "discovery_link"],
  "scenarios": {
    "three_turn_v3": "verified", "three_turn_v2": "verified", "absent_extensions": "verified",
    "reversed_dates": "server_validation", "agent_refusal": "refused", "wrong_receipt": "rejected",
    "expired_receipt": "rejected", "forged_prose": "rejected", "duplicate_events": "verified",
    "late_events": "verified", "conflicting_events": "rejected", "permission_allowed": "verified",
    "automatic_policy": "verified", "denial": "denied", "missing_executable": "invalid_catalog",
    "invalid_catalog": "invalid_catalog", "process_death": "uncertain", "unsupported_callback": "verified",
    "oracle_disagreement": "oracle_disagreement", "budget_exhaustion": "budget_stop", "cancellation": "cancelled",
    "session_load_replay": "rejected", "selection_change": "verified", "mcp_tool_error": "tool_error",
    "missing_identifiers": "partial", "direct_mcp_control": "verified"
  },
  "live_controls": ["default_invocation", "budget_zero", "missing_kiro_bin", "relative_kiro_bin", "unapproved_inventory"],
  "max_line_bytes": 1048576,
  "turn_timeout_seconds": 20,
  "shutdown_timeout_seconds": 5
}
```

## Decision

`PASS` requires the required disposition on every scenario and every live control, exactly the planned number of `session/prompt` requests per scenario with no resend, no unredacted absolute path or secret-like value in stored traces, bounded shutdown of every subprocess, and zero launches of the sentinel. Invocation, oracle result and final answer are scored separately per turn. `FAIL` if any control has the wrong disposition. The baseline's dispositions are descriptive and show which scenarios the canary rule would have accepted wrongly. Live Kiro remains `NOT RUN` with its missing prerequisites listed. All scenarios are scripted and self-authored. A scripted pass validates mechanics only.
