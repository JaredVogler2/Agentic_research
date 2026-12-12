# 04 · Measure request clamping, response trimming and recovery reads

Work in `Agentic_research`. Read the series README, Stage 03 handoff, and sections 3.3 and 7 of [the paper](../when-can-a-coding-agent-stop-reading.md). Build and run the offline meter under `benchmark/evidence/`. Use the pinned fixtures, the real proxy and fake upstreams. The question is how much work a complete, accepted answer requires across all its reads.

## First reproduce the invisible reduction

Use `tests/proxy/fake_upstream.py`'s `list_items` fixture with empty arguments, the original JSON formatting and `proxy/kiro_mcp_proxy.py`'s `DEFAULT_POLICY`. Check the direct call, the arguments after `clamp_args`, the response before `bound_result`, and the result after bounding. Then run the equivalent calls through the local stdio proxy to verify what the live code records.

| Observation on the pinned fixture | Expected |
|---|---|
| Direct call with omitted page size | First 100 items, 4,142 text characters |
| Argument sent after clamping | `per_page=20` injected |
| Fetched page | First 20 items, 829 text characters |
| Existing proxy counters | `raw_chars=829`, `returned_chars=829`, `truncated=false` |
| Comparison of these first responses | 3,313 fewer text characters. Neither response covers the reported population of 1,000. |

If the numbers diverge, capture the revision, request and serialization difference. Keep this locked regression distinct from new fixtures. The supplied fake's `list_items` always returns a prefix and has no usable cursor. Build a separate fixture adapter with genuine ordered pages at one snapshot for the completeness trial.

## Instrument the full read path

1. Trace `Proxy.call_tool`, `clamp_args`, the upstream request, `bound_result` and `Proxy.record`. Add opt-in structured telemetry for experiment runs. Retain the existing stats keys and `benchmark/summarize.py`'s ability to consume legacy logs. Correlate one run, assigned task, arm, attempt, logical action and actual upstream calls. Record both issued and completed or failed calls. A `describe_<server>` operation can execute the target read. Count that upstream read once and identify its purpose.
2. Record tool name, query/snapshot fingerprint, requested and effective page size, whether it was omitted/injected/clamped, page or cursor fingerprint, source-reported total if available, returned row count, coverage state and reason. For a present page size below the cap, record that it was preserved. Capture upstream fetch and response reduction separately. Preserve unmeasured fields as null with a reason.
3. Keep units explicit. Capture fetched and returned text characters on the original regression, and serialized payload bytes at a defined boundary for the complete comparisons. Use a documented UTF-8 serialization or count actual wire bytes, labeling which was used. Separate structured and text representations when both exist. Avoid adding a combined-envelope measure to its components. An unchanged `truncated` flag says nothing about source completeness. Do not convert characters into billed tokens, Kiro credits or dollars.
4. Trace follow-up pages, retries, failed attempts, expansions and spill reads. Instrument the fixture client that opens a spill file since the proxy server cannot observe a later client file read. Record error, timeout and cancellation outcomes. Group totals by assigned task, arm and snapshot and join the Stage 02 verdict. Report total upstream calls, retries, bytes and elapsed time as well as successful completions. A matched direct control estimates a reduction on its source and arguments only. Run it separately so control traffic never inflates the candidate arm's measurements. Log counts, fingerprints and statuses in exported telemetry.

## Run the end-to-end comparisons

Use `FIXTURES` and `RUN` from the README. Provide this entry point, run focused new tests and rerun the existing proxy and benchmark tests.

```sh
python3 -m benchmark.evidence metering --fixtures "$FIXTURES" --out "$RUN/04-metering"
python3 -m pytest -q tests/proxy tests/test_benchmark.py
```

Write the events as JSONL and a paired, machine-readable task summary under the given output directory. Include a unit dictionary, fixture revisions, command and an explicit missingness summary. Distinguish measured provider usage from offline payload sizes in the schema. On an offline run, provider usage is unavailable. For each case capture the expected and observed values and a pass/fail status.

| Comparison | Acceptance gate |
|---|---|
| No clamp, request clamp only, response trim only, both | Vary one mechanism at a time. The recorded stage and measured changes must agree. An omitted size and an explicit oversized size remain distinguishable. Check a small unmodified response and one with non-ASCII content to detect byte/character confusion. |
| Whole task over a paged source | Place an answer-changing record only on a later page behind a nonterminal first page. Compare the raw direct loop, bounded first page, bounded complete loop and Stage 03 exact view. Check final value and attribution independently. Show first-call and whole-task measurements side by side, even when paging increases total traffic. Mark the first-page-only answer partial. |
| Cursor and snapshot failure | Inject a repeated cursor, an upstream failure before the final page, an unknown total without a documented end condition, and a page from a different revision. Bound retries. A caller may restart on a fresh snapshot, preserving both attempts. None of the mixed or incomplete sequences may produce a complete result. |
| Recovery and counting | Request a selective expansion and exercise a client spill read. Attribute each action and its cost to its originating task. Reconcile issued calls and retries against a separate fake-upstream log. Add concurrent calls with distinct IDs and a zero-success arm. The latter has undefined cost per accepted task and still reports attempted cost. |

Fail the command on a regression, a missing required offline observation, a false complete result or an unreconciled call. In `$RUN/04-metering/EVIDENCE.md` document which fields come from each layer and which require a provider-backed session. Hand off the event schema, exact test commands and artifact paths to Stage 05.
