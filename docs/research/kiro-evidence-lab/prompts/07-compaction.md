# 07. Preserve open obligations through compaction and memory reuse

## Build

Read the [shared contract](../README.md), [candidate D](../../independent-review/TECHNIQUES.md), stages 04 and [06](06-claims.md) evidence, and the stage 05 event schema. Recheck one stale membership case and one unresolved claim. Build a standard-library ledger and replay command under `benchmark/lab/compaction.py`. Register `compaction` and add `tests/test_lab_compaction.py`. Preserve existing changes. Use synthetic transcripts offline. Do not trigger a real compaction, read conversation history, launch an agent, change global settings or contact a provider.

### Implement durable state

1. Obtain the required obligations from the task contract and trusted client events. Assign stable IDs, dependency IDs, owner, session, workspace and branch identity, query and authorization scope, snapshot, last supporting receipt digest, status and bounded next action. Keep open, awaiting review, satisfied, contradicted and stale distinct. Only stage 06 verification may close an evidence obligation. Preserve a correction or revocation as a new event. A generated summary cannot grant consent or mark work complete.
2. Persist a versioned private checkpoint with a monotonic sequence, prior digest, run identity and canonical sorted records. Write atomically under a validated private run root. Reject symlinks, ambiguous ownership, wrong scope, out-of-order transitions and corrupt or rolled-back state against a trusted checkpoint. If no independent sequence anchor exists, document that limit. Keep raw summaries, hidden reasoning, credentials, absolute paths and sensitive tool content out. Bound retention and define expiration.
3. Provide opt-in command-hook examples under the lab, outside active settings. Check [compaction](https://kiro.dev/docs/compaction/) and [hook types](https://kiro.dev/docs/hooks/types/). IDE 1.4.121+ and CLI V3 3.1+ document `PreCompact` and `PostCompact`. Omit matchers for all reasons. CLI reason filtering starts at 3.9. On pre-event, flush the checkpoint and return compact guidance. IDE passes it to the summarizer, CLI can add up to 3,000 characters to context. On post-event emit a bounded list of outstanding IDs and an authorized lookup handle for overflow. Do not blindly follow `summary_path` or assume a complete summary. Post-event cannot undo compaction. Report persistence failures and require revalidation before export.
4. For Web or other clients without these events, use explicit ACP checkpoints at turn boundaries or a next-session handoff. Label simulated boundaries. On restore verify owner and revision, recheck receipts with stage 04 including newly eligible rows, reopen invalidated dependents, and require a fresh authorized read for gaps. Never restore old pending permissions or infer task completion from session replay. Make duplicate events idempotent.

### Measure continuity and correctness

Freeze the controls and decision rule before comparing no compaction, supplied summary alone, a short structured checklist and the ledger on identical traces. Record the independent set of outstanding and completed IDs immediately before each boundary. Force omissions, a fabricated completion, identical totals with changed membership, branch switch, partial page, crash between events, duplicate callback, expired handle, missing pre-event, overlong restoration and a second compaction. Include a clean unchanged control. Test that sensitive text never appears in output.

```sh
python3 -m pytest -q -rs tests/test_lab_compaction.py
python3 -m benchmark.lab compaction --run-root "$LAB_RUN"
```

Require zero silent closures and cross-owner leaks on the controls. Measure omitted open IDs per required open ID, spurious reopenings per still-valid completion, stale claims used per stale opportunity, full task recovery per assignment and restoration characters. Report the visible first response separately from recovery after expansion. Keep failed restores in the denominator. A retained ID proves neither model attention nor semantic success.

Write `$LAB_RUN/07-compaction/summary.json` and `$LAB_RUN/07-compaction/EVIDENCE.md` using the shared schema. Include input digests, commands, failure cases, evidence labels, limitations and `python3 -m benchmark.lab routing --run-root "$LAB_RUN"` for [stage 08](08-routing.md). Mark actual hook firing and live model effects `NOT RUN` with reasons. Keep generated evidence private. Only `python3 -m benchmark.evidence publish` may publish supported results.
