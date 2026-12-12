# 03 · Build and challenge query-specific MCP views

Use this prompt in the `Agentic_research` checkout. Read the series README, the Stage 02 verifier handoff, and sections 3.1, 3.2, 3.4 and 5A of [the paper](../when-can-a-coding-agent-stop-reading.md). Deliver working code, tests and a generated case report. Work locally with the pinned synthetic fixtures.

## Establish the controls

1. Reproduce Stage 02's `verify` gate. Locate its independent oracle and fixture manifest. If an input or a prerequisite is missing, report the path and failing command. Keep the oracle on the grading side. Implement the candidate from the pinned ACP tool contract without calling the oracle or loading its expected answers.
2. Give the same inputs to the raw job list, the existing bounded list, the plain domain summary specified in `ACP_test/prompt_build_series/02_demo_mcp_server.md`, and a new query-specific view. Reuse the existing summary if available. Otherwise implement it for the local fixture adapter. The domain summary is the closest practical competitor. Keep the existing public proxy defaults and include the full serialized size of each arm's response.
3. Read `proxy/kiro_mcp_proxy.py`, particularly `refresh_tools`, `bound_text`, `bound_result` and `call_tool`. Discovery copies upstream tool metadata including any `outputSchema`. Bounding may remove changed `structuredContent`. If a result already has a text block, the bounded structured value can also be absent from the text. A green client card, a generic text block or the presence of an advertised schema is insufficient evidence of a valid payload.

## Implement the candidate

- Put the experiment under `benchmark/evidence/`. Add a versioned, read-only fixture MCP tool for the CC4 hours total, contributing count and source attribution for the normalized inclusive date window and optional aircraft ID. Use the specification's default filter semantics and numeric precision. Validate dates, inconsistent bounds and unsupported claim names. Publish an input and output schema with the versioned tool. Leave existing tool names as independent controls.
- Compute the answer over the complete authorized selection. The source adapter must distinguish a consistent complete selection, a known partial page, and unknown coverage. Record the canonical query, snapshot ID, permitted claim, coverage, answer and source IDs or their digest, contributor count, and a fresh server-generated `receiptId` for each invocation. Log it alongside the serving process’s `processRunId`, which stays stable for that process’s lifetime. Keep that log outside the agent working directory for the stage 05 correlation test. Empty complete selection is a valid zero. A page of zero rows with unknown coverage is insufficient. Return a typed partial result or error with an actionable next read when exactness cannot be established.
- Offer bounded, selective expansion for source IDs or supporting fields at the same snapshot. Bind the opaque handle to query, allowed scope, snapshot and expiration. Recheck scope at expansion. A stored snapshot can answer an explicitly historical request. For a request for the current answer, compare against the current source revision and requery on change. If the historical snapshot is unavailable, return an expired/stale status and the rerun action. A matching digest over the old contributing rows cannot detect previously excluded rows entering the week.
- Carry the envelope through local MCP discovery and invocation, directly and via the proxy. Validate the received structured object against the schema that client actually discovered. Also return a canonical serialized JSON text representation for compatible readers and check that the two decode to equivalent evidence. Use explicit versioned projection handling where ordinary truncation would break the declared schema. If negotiation, bounds or redaction prevent faithful delivery, expose an honest partial result or protocol error. Keep full spill payloads out of case reports.

## Run and grade

Use the README settings for `FIXTURES` (the pinned `ACP_test/reference` directory) and `RUN` (the run root, ordinarily `.kiro-validation/dev`). Implement the following entry point. Repeat it under a second run root with fresh fixture state. Compare normalized reports after excluding generated execution IDs, handle tokens and timestamps, retaining the fields that establish their bindings.

```sh
python3 -m benchmark.evidence views --fixtures "$FIXTURES" --out "$RUN/03-views"
python3 -m pytest -q tests/proxy
```

Add and run focused tests for the new command, MCP discovery, wire responses and expansion. Write a machine-readable report under the supplied `--out` directory with case, arm, snapshot, expected and observed status, oracle verdict, response size with units, and read/expansion counts. Distinguish an expected failure of a lossy control from a failed gate for the new implementation.

| Case | Required observation |
|---|---|
| Baseline and changed weekly answer | Check the five published examples against the independent oracle. For the weekly query, six contributors total 12.25 hours. Swap only actual hours on J101-04 and J102-02. The cap-three control has identical visible evidence after removing only its random spill path. The exact view changes to 11.25 and matches the oracle's IDs. |
| Equal totals, wrong provenance | Reject the wrong job set even when count and sum are correct. A request for the full per-aircraft breakdown requires a view that supplies that breakdown or an additional read. |
| Truthful transport | Send structured-only, text-only and combined transport fixtures, including an unrelated text preamble plus structured data. Reject mismatched text/structured values, missing required fields and a purported complete answer derived from a partial page. Capture the actual advertised tool schema. |
| Freshness and expansion | Mutate an originally excluded CC4 job into the week, mutate an irrelevant CC3 row, and retain an unchanged control. Exercise a valid handle, expired handle, wrong scope and changed snapshot. Historical expansion must return the old permitted evidence or an explicit failure. A current answer must agree with a fresh oracle run. Use a controlled clock. |

Exit nonzero for unexplained discrepancies, false complete results or candidate contract failures. In `$RUN/03-views/EVIDENCE.md` list the exact commands, fixture and schema versions, changed paths, output location and what was exercised on the MCP wire. Mark local fixture results as offline evidence and name Stage 04 as the next step.
