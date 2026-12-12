# Stage 05 · Prove which tool Kiro called

## Prompt for Kiro

Build a local Agent Client Protocol (ACP) recorder and a canary for the wrapped Model Context Protocol (MCP) service from stage 03. A user should be able to tell whether a particular Kiro turn called that service, whether the service computed the correct answer, and whether the run yielded usable cost data. A passing offline suite is sufficient to finish implementing this stage. Run the offline suite as part of this prompt. A live run requires a separate operator invocation.

Read the series README, the stage 03 tool contract, the stage 04 meter, and sections 3 and 6 of [the paper](../when-can-a-coding-agent-stop-reading.md). Read the earlier handoffs in `$RUN/01-replay`, `$RUN/02-verify`, `$RUN/03-views` and `$RUN/04-metering`. Use the existing fixture manifest, independent oracle, privacy conventions and run IDs. Reuse an existing local ACP adapter if it is present and passes the contract below. In *ACP_test*, consult the [protocol reference](https://github.com/JaredVogler2/ACP_test/blob/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/docs/PROTOCOL_REFERENCE.md) and [live proof criteria](https://github.com/JaredVogler2/ACP_test/blob/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/prompt_build_series/05_live_mcp_proof_and_configuration.md).

### Entry points and inputs

Use the README variables. `FIXTURES` points directly to the pinned `ACP_test/reference` directory and `RUN` ordinarily resolves to `.kiro-validation/dev`. Implement and run this offline command.

```sh
python3 -m benchmark.evidence canary --fixtures "$FIXTURES" --out "$RUN/05-canary"
```

Provide the following separate operator entry point. `BUDGET_CREDITS` must come from the operator.

```sh
python3 -m benchmark.evidence canary --fixtures "$FIXTURES" --out "$RUN/05-canary" --live --budget-credits "$BUDGET_CREDITS"
```

The default command runs a direct local MCP control and scripted ACP subprocess scenarios without credentials, Kiro, or network access. Treat fixtures as synthetic. Place a fresh run directory under the supplied output root so repeated runs preserve their own receipts. Keep fixture answers, oracle code and private server-side receipt logs outside the agent workspace. Supply Kiro only the task’s dates, scope, requested output fields and approved tool identity.

Require both the live switch and a positive finite user-supplied credit budget for live mode. Check the approved CLI, existing organization sign-in, allowed tool configuration and metering arrangements before dispatch. Use a dedicated workspace, a fresh synthetic MCP process and an approved local executable launched with argument arrays. Keep global settings untouched. If a prerequisite is unavailable, write a specific live-not-run status. Display the exact invocation the operator can use later. Distinguish a checkpoint budget (check before each new turn, reconcile after it) from a hard cap. Ask which applies if the operator specifies a budget without that distinction. A post-turn usage observation cannot enforce a hard in-flight cap. For a requested hard cap, verify the enforcement mechanism before dispatch. For a checkpoint budget, record possible overrun and stop issuing work once funds are exhausted. Do not initiate sign-in, switch accounts, extract credentials, or substitute a commercial service for an approved organization profile.

### Record the actual protocol

1. Run the local direct control against the same wrapped tool and verify its response against the independent oracle. Give it its own process and receipts. Label the transport `direct_mcp`.
2. For ACP, start the selected engine explicitly where supported. Record sanitized CLI build/engine, negotiated protocol, available controls and observed tool representation. V2 and V3 can both negotiate ACP v1. In V3, gate optional methods on the running server’s advertised extensions and select model or effort only from returned configuration options. Keep version-specific decoding in the adapter. Register update and permission handlers before opening/loading the session. Unsupported callbacks receive a protocol error.
3. Attach only the approved synthetic stdio tool definition to a new session. Use one active prompt. Associate notifications with the session, correlate tool updates by tool call ID and retain the original request ID. Honor the client’s actual permission choice from the offered options. On cancellation, settle pending permissions as cancelled, consume late updates, and wait for the terminal prompt response or bounded timeout. On disconnect, record uncertainty. Never automatically resend a prompt or rerun a paid case.
4. Correlate two independent views. From the actual tool result take the receipt, process run ID and normalized result. From the server-side log require a fresh matching invocation in this run, with the same tool, arguments and snapshot. Prefer structured output, support the versioned serialized-text equivalent inside a tool result, and reject conflicting representations. A final assistant message quoting a receipt, a display title, or an old log line cannot complete the correlation. Compare the result and the assistant’s answer independently to the oracle. A correctly routed call may still compute the wrong total or be misreported by the agent.
5. Feed sanitized observations to the stage 04 meter once per logical event. Count direct calls separately. Mark replayed or ambiguous events and incomplete meter intervals. Store timestamps, IDs, digests, stop reason, expected/observed error classes, metering source and unit when observable. Represent missing measurements as unknown. Exclude credentials, environment values, private payloads, absolute paths and model reasoning from the saved report.

### Prove the recorder offline

Implement a small local subprocess that exchanges newline-delimited JSON-RPC on stdin/stdout using deterministic canned transcripts. Exercise the same transport and reducer as live mode. Include V2 and V3 capability advertisements, structured and text tool results, unknown optional metadata, a missing tool result, stale and mismatched receipts, duplicate/replayed tool updates, a denial, cancellation followed by a late update, a disconnect before the prompt response, and an oracle disagreement after a genuine tool event. Include an optimistic final answer with no matching server log. Assert the resulting evidence states, grade, metering coverage and prompt count. No scripted run may report a live invocation. Include an entry-point test demonstrating that ordinary test discovery and a default command never launch the paid CLI.

### Run the two live cases only on explicit invocation

- **Positive.** Ask Kiro to use the approved summary tool to report weekly CC4 actual hours and contributing job IDs for December 1–7, 2026 inclusive. Obtain a fresh server receipt and check the hidden expected answer. A full live pass requires the terminal prompt response, a correlated tool result, an independently observed invocation, and the correct answer.
- **Negative.** In a fresh session within the remaining budget, request the same approved tool with a fixture-defined invalid date range. Require a correlated server-side validation rejection and an accurate user-facing error without an invented total. Distinguish client-side validation or an agent’s refusal to issue the call from a verified server rejection. Never forward an unexpected tool or grant a new permission to force the negative case.

### Outputs and completion gate

Under the run directory write a machine-readable case report, a bounded sanitized event trace, and the stage 04 meter records. Report mode, case, run/session/turn/tool-call correlation where available, route evidence, oracle result, answer grade, budget and observed usage separately. Distinguish verified direct MCP, scripted ACP, fully correlated live ACP, partial evidence, known failure, and live not run. A missing credit field can leave billing unresolved even when execution was verified. Preserve failed and incomplete cases for the evaluation denominator.

Run the offline entry point and relevant tests. Report exact commands, paths and case counts. Expected negative controls pass the *test* when the recorder assigns the intended failure or partial state. Keep a skipped live case visible. Only a live run with both expected case outcomes can pass the live canary gate. [Kiro V3 ACP migration](https://kiro.dev/docs/cli/v3/acp-migration/) · [ACP prompt turns](https://agentclientprotocol.com/protocol/v1/prompt-turn)
