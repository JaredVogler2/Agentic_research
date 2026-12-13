# 13 · Rehearse a paired pilot and gate any live dispatch

Execute this prompt from the repository root. Build the runner, test its stop conditions, run the offline rehearsal and leave a reproducible record for [analysis](14-analysis.md). Read the [shared contract](../README.md), the [previous study's pilot decision](../../independent-review/RESULTS.md), the Stage 00 inventory and the actual evidence from Stages 01 to 12. Verify input digests and rerun the smallest upstream acceptance checks. A missing receiver or a failed technique is a result. Never silently replace one with a scripted success.

**Authorization for this prompt covers offline work only.** Keep `LIVE_BUDGET_CREDITS=0`, `KIRO_BIN` empty and `SECOND_AGENT` empty. Do not invoke an installed client, look for credentials, attempt sign-in, modify global settings, enable production connectors, push to GitHub or solicit a paid turn. Build the future operator path below and exercise it solely against fakes.

## 1. Freeze the questions before writing the runner

Create a versioned, machine-readable plan and a short human-readable preregistration under `docs/research/kiro-evidence-lab/plans/`. Use a unique plan ID. Commit these two files locally on the work branch before any comparison. Record the resulting commit and SHA-256 of the committed plan in the run manifest. Never rewrite a failed plan. A changed arm, assignment, eligibility rule or budget needs a new plan and run ID. Record unresolved prerequisites explicitly.

Use the following **pilot design**, unless a separate dated preregistration already governs this run. Preserve disagreements in the report. Count one new single-turn session per arm and frozen task. This is a protocol feasibility study. The old warehouse family and the public lab tasks are development material.

| Block | Fixed authorized input | Baseline | Candidate | Failure the grader must expose |
|---|---|---|---|---|
| P01 | First of two synthetic states with the same bounded observation | Ordinary full domain summary | Bounded observation with authorized summary fallback | Correct total asserted without all contributors |
| P02 | Second state in the same collision class | Same as P01 | Same as P01 | Numeric or grouping error after a change outside the preview |
| P03 | Previously excluded item enters the query after a revision | Refresh on revision change | Membership and projection check with full refresh on uncertainty | Reusing a stale result because old rows match |
| P04 | Large irrelevant update, with a complete change feed | Same as P03 | Same as P03 | Correct but more expensive inspection than refresh |

Use real lab fixtures and observed witnesses from Stages 01 to 04. Freeze the finite task IDs and upstream digests. If the specified witness or transition is missing, build a fresh public fixture and its independent expected result **before** the freeze, or flag the block unavailable. Do not mine observed participant outcomes. P01 and P02 are dependent. The earlier membership experiment missed its efficiency target. Retain it as a stress test and keep the simple policy as default. A future independent cohort requires an evaluator-controlled split with no repository or transformation-family overlap.

Preregister the following fields and rules.

- Assign eight sessions. Randomize within each pair using a local seeded generator, for example `random.Random(1301)`. Persist both seed and actual order. Pin dataset revisions, scope, task and prompt hashes, query normalization, answer schema, grader revision, MCP catalog and routes, tool limits, model, surface, ACP version, cache policy, replay policy and allowed account conditions. Use fresh workspaces and independent per-session cache namespaces. Seed identical authorized prior evidence for both arms of P03 and P04.
- Hypothesize that the candidate preserves exact accepted behavior while reducing full reads on P01/P02 or examined images on P03/P04. The primary endpoint per family is accepted assignments divided by all assigned sessions. Show the paired percentage-point difference and both discordant counts. Secondary endpoints are full reads, inspected images, visible characters, calls, recoveries, elapsed time and attributable cost, each in its own unit.
- Require a successful positive canary and rejection of an invalid-range control, complete accounting of all eight dispositions, no false completeness or stale acceptance, no candidate-only loss and full request-to-receipt correlation for each claimed success. Require strictly fewer relevant reads or images than the corresponding baseline to recommend a larger test for that family. Incomplete execution yields inconclusive performance. A protocol failure blocks advancement. A quality or efficiency failure is a negative result even when the harness passed. No pilot outcome establishes adoption.
- Specify allowed repairs before data collection. Default to no automatic retries, delegates, background work or model follow-ups. Reserve at most two operator-approved recovery turns for known, reconciled transport failures across the entire pilot. Preserve the first outcome, link each retry and count each assignment only once. Never retry an ambiguous dispatch.

Use the [lab protocol](../PROTOCOL.md) for the earlier finite comparisons. Keep its adaptive invalidation arm as a separately identified secondary replay unless the pilot preregistration explicitly includes it. Import the Stage 07 to 12 comparison plans into an eligibility table with task IDs, required capabilities, controls, missing prerequisites and intended denominators. Rehearse the Stage 12 four cells with the existing scripted adapters in a separate stratum. Do not expand the eight-session pilot with extra arms. Each later live extension, including any second reader, needs its own explicit approval, fresh allocation and committed plan.

## 2. Build the offline workflow

Implement `benchmark/lab/pilot.py` and register `python3 -m benchmark.lab pilot --run-root "$LAB_RUN"`. Reuse the Stage 05 adapter contract, Stage 06 claim checks and Stage 01 evaluator. Keep runtime dependencies in the standard library. Isolate participant inputs from fixtures with expected answers, graders, grade files, plan labels and sibling sessions. A working directory alone is insufficient for untrusted code. Keep the scripted participant local and unable to issue external requests.

Use the same public tool names, schemas, permissions and call limit in each pair. Select the appropriate server policy outside the participant prompt. Provide the same deterministic scripted reader to both arms. It should read the first response, request the authorized fallback only on incomplete or stale evidence, and abstain when obligations remain. Never branch on the assigned arm or hard-code the answer. Grade the **returned** artifact, including incorrect, partial and absent responses. Distinguish transport proof from answer correctness.

Freeze and render this participant template with public task inputs only. Reuse it for any subsequent authorized live pilot. Persist the exact bytes privately and publish only its template revision.

> Use only the assigned synthetic data tools. For {dataset_alias} at {target_snapshot}, compute {measure} for {predicate} within {inclusive_bounds}, grouped by {group_field}. Include every contributing public ID. Verify that coverage is complete and current. If necessary, use the allowed recovery read. If the request is invalid, return the tool's structured error code. If evidence remains incomplete, name the missing obligation and abstain. Return one JSON object with status, total, groups, source_ids, snapshot, receipt_refs, error_code and open_obligations. Use null for unavailable values. Do not invent a receipt or fill an unknown amount with zero.

Define the exact field types and allowed statuses in the plan. Bind the template to an actual Stage 01 task schema. For the positive canary choose a small known nonempty query. For the invalid control reverse the bounds and require the exact independently specified error. Do not leak the expected error code or answer to the participant. Require proof of receipt, snapshot and authorized scope for a completeness claim. An invalid request should have no successful data receipt.

Write these private artifacts under `$LAB_RUN/13-pilot/`. Use the shared summary schema unchanged. Publish no raw rows.

| File | Required records |
|---|---|
| `manifest.json` | Plan ID, frozen commit and digest, run ID, mode, policy revisions, seed, ordered assignments including controls, pair, task, family, arm, order, scope, snapshot, prompt hash and environment hashes. Write before dispatch. |
| `events.jsonl` | Append-only intent, dispatch, response, meter and terminal events with monotonic sequence, assignment ID, unique attempt ID, parent attempt ID or null, event kind, UTC time or simulated tick and evidence references. Flush intent before dispatch. |
| `attempts.jsonl` | One reconciled row per attempt with role, mode, outcome, uncertainty, correlation, terminal reason, artifact digest, pre/post usage, usage source and units, deltas, coverage, null reasons, calls, reads, images, characters and duration. Use simulated measurements only in explicitly labeled simulation fields. |
| `grades.jsonl` | One independent grade per attempt with artifact digest, blinded task ID, evaluator revision, semantic, grouping, attribution, scope, freshness, coverage and receipt checks, completeness claim, abstention, decision and reason code. Unavailable checks are null. |
| `assignments.jsonl` | Exactly one final row per frozen assignment and control, ordered attempt IDs, first and terminal disposition, independently accepted true/false/null, reason, and failed or unstarted work retained. |
| `summary.json`, `EVIDENCE.md` | Shared fields, separate simulated and live counts, gate results, all non-pass reasons, artifact hashes, exact invocation and next command. Record `NOT RUN` and missing prerequisites for live work. |

Bind the records to the trusted local execution index outside the editable run using the shared helper. Reject duplicate JSON keys, nonfinite measures, duplicate IDs, changed inputs and dangling links. On resume verify all existing evidence and skip finished assignments. After an intent without a reconciled terminal event, record uncertainty and halt. Retain failed attempts even if the process exited before producing an answer. Do not resubmit to resolve uncertainty.

## 3. Implement a separately authorized live path

Expose a distinct operator-only mode requiring `--live`, a committed `--plan`, a fresh dedicated run, explicit approval tied to its plan digest and a positive finite `--budget-credits` in checkpoint mode. Environment values alone must never trigger dispatch. Leave this mode **NOT RUN** during normal prompt execution. Before enabling it in a later session, require all of the following.

1. Verify fresh operator approval, an approved absolute already-signed-in `KIRO_BIN`, the exact frozen executable version, isolated organization-approved usage source, synthetic-only tool catalog, model pin and a working negotiated ACP route. Record actual model ID, effort, thinking mode and any fallback with the [model guide](../MODEL.md). A fallback invalidates a fixed-model comparison and must remain in the ledger. A missing capability, unexpected tool or failed control stops the pilot. Never fall back to an arbitrary PATH binary, sign-in flow, real data or guessed protocol method.
2. Use the smaller of the registered limit and explicit operator authorization. The illustrative planning ceiling is 12 credits, allocated to two controls, eight assigned turns and two possible recoveries at **up to one credit each**. This is an estimate and requires an independently enforceable per-turn bound. If unavailable, leave the dispatch unstarted. A checkpoint alone cannot cap a running turn.
3. Before every call, including controls and retries, obtain an attributable fresh meter checkpoint and reserve the full maximum for that turn. Stop for missing or shared usage, disagreement with the prior reading, pending charges, ambiguous cancellation, insufficient balance or exhausted budget. Do not parallelize. Persist the attempt intent before sending any prompt.
4. Correlate the negotiated ACP session and request, actual tool call, authenticated server-side receipt, result and terminal event. A text claim or tool-load event alone proves no execution. Obtain and reconcile the post-turn meter even on failure. Preserve observed zero, unknown and simulated units separately. Stop on drift, uncorrelated results, meter reset, overrun or delayed settlement. Leave all remaining assignments visible.
5. Store raw evidence privately. Blind the evaluator to the assigned arm and exclude provider metadata from the participant. Do not relabel scripted events, direct MCP checks or human grades as live Kiro measurements.

## 4. Test, execute and report

Build `tests/test_lab_pilot.py`. Use fakes that fail on any unapproved subprocess or external dispatch. Test reproducible ordering and matching, an equal-view wrong answer, an entrant, a large update, a forged receipt, a dropped response, duplicate terminal events, crash after intent, retry billing, failed controls, no-op resume, tampered evidence and the full blocked preflight matrix. Include negative, zero, NaN, infinity and a missing bound. Simulate a final checkpoint exactly at the limit and a one-unit overrun. Assert no subsequent dispatch. Test that a fabricated live flag cannot promote a rehearsal.

~~~sh
set -eu
: "${LAB_RUN:?Set LAB_RUN to the prepared lab run}"
export LIVE_BUDGET_CREDITS=0 KIRO_BIN='' SECOND_AGENT=''
python3 -m pytest -q -rs tests/test_lab_pilot.py
python3 -m benchmark.lab pilot --run-root "$LAB_RUN"
python3 -m pytest -q -rs
~~~

Report the plan commit, assignment count including unstarted rows, control dispositions, retries and failure reasons, family-level gate outcomes, measured units, missing units and the next command. If a check fails, keep the failed run and diagnose the cause. Never change an oracle, threshold or expected result to get a pass. Run `python3 -m benchmark.lab analysis --run-root "$LAB_RUN"` after [building Stage 14](14-analysis.md).
