# Offline results and pilot decision

**Advance the view audit to an independent test. Keep the simple revision check for freshness.** Deterministic offline results from [published aggregates](comparison.json). No agent selected a tool or answered these tasks.

[Preregistered](PREREGISTRATION.md) at ba81741, self-authored warehouse family and labels frozen at 511dcb6, runtime at ba9a621 and evaluator at c7ee6af. The implementation imports no evaluation data. The evaluator supplies candidate views and separate SQL answers. The family was withheld from the runtime, but the same author selected the workload, knew the hypotheses and wrote both sides. This is development evidence. No independent confirmation or population confidence interval is warranted.

## A. Detecting insufficient observations

There were 81 states (four shelves, each unavailable or ready with one or two units), 11 views per state and 891 shared observations. The answer includes per-zone units and sorted contributor identities. A projection is lossy when two identical observations require different answers.

| Search | Lossy projections detected | Lossless controls flagged | View-key operations |
|---|---:|---:|---:|
| Compare against the all-unavailable anchor | 1/8 | 0/3 | 880 pair comparisons |
| Exhaustive reference | 8/8 | 0/3 | 35,640 pair comparisons |
| Group by canonical view | 8/8 | 0/3 | 891 dictionary probes |

All 11 evaluations completed. All 76 violating classes had distinct valid witness pairs, and the sets matched the exhaustive reference in 11/11 projections. No collision in full rows, plain summary or summary plus count. Only the first-two preview collided with the anchor. When the view contains just contributor IDs, a shelf becoming ready changes the view from the empty anchor. Changing its quantity from one to two then leaves IDs unchanged. The second comparison is missing from an anchor-only check.

**Decision rule passed.** The reference ties on detection. The work comparison counts abstract operations, excluding serialization, hashing, storage and generation. The algorithm keeps one answer per distinct view, so high cardinality can erase practical gains. Grouping cannot prove sufficiency outside the enumerated states. Reordering object keys is treated as semantically irrelevant. Array order and numeric JSON representations are retained. This experiment excludes transport metadata by defining the view at the semantic adapter. Different wire receipts could distinguish the messages without helping a reader infer the answer.

## B. Deciding whether to reuse a cached answer

Each arm received 16 transition types at three table sizes (8, 32 and 128). Current SQL answers changed on 33/48. A record image is a row examined by the check or fallback, including both versions when applicable. This measures logical reads within the decision, excluding the cost of creating and delivering a trusted feed. No assignments crashed, timed out or were removed.

| Policy | Correct | Reused | Stale among reused | Refreshed despite same answer | Images |
|---|---:|---:|---:|---:|---:|
| Plain summary | 48/48 | 0 | undefined | 15 | 2,688 |
| Same revision else summary | 48/48 | 3 | 0/3 | 12 | 2,520 |
| Check old IDs only | 42/48 | 12 | 6/12 | 9 | 2,076 |
| Check membership and projection | 48/48 | 12 | 0/12 | 3 | 2,739 |

**Quality passed, efficiency failed.** The proposed check inspected 51 more images than full refresh and 219 more than revision equality. It exceeded a rescan on 30/48 transitions. Unseen insertions and entrants account for all six old-ID errors. Membership reuse avoided three scans each on irrelevant member comments and nonmember changes (six images per type versus 168 each). Bulk note edits alone cost 336 versus 168. Bulk with a late entrant cost 504 versus 168. Missing and discontinuous feeds and changed authorization scope each forced full refresh. Reuse after a scope change would be impermissible even when the authorized result happens to be identical.

The counts are exact for this fixed workload. With only one designed domain, 48 correlated transitions do not establish a production error bound. A different mix of bulk changes can reverse the ranking. A size cutoff is an untested follow-up. Do not tune a cutoff on this suite and label it held out.

## Live Kiro and second receiver

**NOT RUN.** Budget 0, no approved signed-in executable, no live ACP adapter, no second receiver and no separately controlled holdout. Zero live attempts. Credit usage, API costs, cache volumes, tokens, end-to-end latency, reader recovery, patch acceptance, developer time and adoption benefit are unavailable. The earlier 52 scripted assignments supply none of these estimates.

**Next experiment, estimated 0 Kiro credits.** Have an independent maintainer freeze an unseen schema and eight projections including two lossless controls. Run the audit and plain summary through direct and proxied local MCP. Preserve full observations and identify which transport fields the agent can actually use. Require all seeded collisions found, no invalid witnesses and no control flagged. Estimate one reviewer hour for setup and adjudication, subject to fixture availability.

**Later pilot, estimated planning ceiling 12 credits, actual consumption unknown.** Requires a new positive authorization, approved CLI, version-negotiated ACP runner, isolated usage source and a test-only MCP catalog. Preregister four matched pairs, two off-anchor witness tasks comparing a bounded view with a summary fallback against the plain summary, and two changing-snapshot tasks comparing membership reuse against revision refresh. Use one fixed model, identical allowed tools and separate fresh sessions, randomize order within each pair, and blind the grader to the arm. Include an entrant and a large update. No real connectors, automatic continuing hooks or delegates.

Reserve up to two one-credit checkpoints for canary and invalid-range control, eight for assigned turns and two for recovery. This is a proposed allocation, not a measured per-turn price. Confirm an enforceable maximum before every turn. If unavailable, do not dispatch. Check and reconcile usage before and after each attempt, halt on ambiguity, failed correlation or insufficient headroom, and record all attempts including failures and retries. No automatic replacement. Correlate the negotiated session, request, tool, server receipt and terminal response. Independently grade whole answers, source IDs, groups, stale use and abstention across all assigned tasks. Keep unattempted assignments visible. Pilot estimates are for feasibility and discordance only.

## Verification

Deterministic offline. Python 3.12.14 with pytest 9.2.0 and local loopback enabled gave 220 passed, one skip (PowerShell installer, no pwsh), one third-party AnyIO pytest deprecation warning. The Power rebuild and drift check, changed-file validation and Git whitespace check passed. A second clean run reproduced the stage publication and comparison JSON byte for byte. The independent review of the historical publication and its separate budget verification caveat are in [REVIEW.md](REVIEW.md).
