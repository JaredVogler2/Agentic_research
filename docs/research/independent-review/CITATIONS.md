# Claims and citation audit

Line references use the reviewed snapshot `8984fca`. **A** denotes [When can a coding agent stop reading?](../when-can-a-coding-agent-stop-reading.md), **B** denotes [Evidence-budgeted progressive disclosure](../evidence-budgeted-progressive-disclosure.md), **R** denotes the [offline report](../validation-results/offline-validation-report.md). Source retrieval was on 2026-12-13 UTC. Reported effects from other studies are **documented**. This review did not replicate their experiments.

## Findings

| Severity and location | Command or check | Expected | Observed and impact | Proposed correction |
|---|---|---|---|---|
| High, R52-56 and R65, `benchmark/evidence/trial.py` 382-384, 402-403, 431, 509 and `report.py` 195-196, 220, 240-244, 308-309 | Terminal ledger recount below, scripted | Each published label reflects an observed test, review or verification | 45 complete responses with artifacts, including 10 rejected, provide no verification event. Agreement of 12/15 includes three failed starts and three unresolved attempts where neither test nor review was recorded. Only 6/9 actual pairs agree. Thirteen missing ACP grouping checks include seven exact responses, five invalid inputs and one bounded partial. Of 15 freshness positives, 14 pass by task kind, only one by snapshot comparison. Five SQL grouping and coverage successes copy equality against a scalar result with IDs and a snapshot. No SQL group or page was checked. | Publish commitment and rejection counts under their observed names. Require two observations for agreement. Split omitted and inapplicable checks. Report unsupported measures as unavailable. |
| Medium, A83 | `curl -LsS https://arxiv.org/abs/2606.14066v4` and v2 full text, documented | A cited workload estimate has a current source or a status caveat | The 300-trajectory figures and $282.47 vs $208.92 plus an estimated $4.52 appear in v2. The authors withdrew v4 on June 30 over product IP. Treating this as independent affirmative evidence overstates support. | Flag the withdrawal next to the historical figures. Avoid relying on them for expected savings. |
| Medium, A97 | `curl -LsS https://arxiv.org/html/2603.00520` and the linked abstract, documented | SWE-ABS percentage agrees with numerator and denominator | The abstract indeed says 19.71%. The [article](https://arxiv.org/html/2603.00520) reports 2,184 of 11,041, or 19.78%. The rejection finding survives. | Cite article counts and flag version disagreement. |
| Medium, B33, 53, 168-178, 247-313, 377 and `benchmark/evidence_budget.py` 182-205 | Manifest probe below, `git log --oneline -- docs/research/evidence-budgeted-progressive-disclosure.md`, deterministic offline | A readiness check verifies the actual SQL guard and a preregistration freezes an endpoint and floor | Any matcher starting with `@bounded/` clears the SQL warning regardless of action or scope. B offers possible endpoints and factors, with instructions to predeclare one. No single prespecified comparison supports schema-first as the strongest default. | Check the intended action, trigger and SQL namespace together. Call this a proposed protocol. Freeze it before a trial and include one direct filtered fetch. |
| Medium, B144-166, 192 and `benchmark/evidence_budget.py` 450, 681-699 | Verification before regeneration below, deterministic offline | Verify the committed artifacts on a supported interpreter, with a specific explanation of environmental drift | Python 3.12.14 reports three generic failures. The sole changed data field in regenerated experiment JSON is `python_version` from 3.11.15, plus its resulting experiment digest. Manifest and receipts match exactly. Patch-level equality follows from the full version string comparison. The paper's same-version qualification is material. | Preserve strict verification and name both interpreter versions in diagnostics. Separate provenance drift from a metric mismatch. |
| Low, B386-388 | Open arXiv records below, [NeurIPS proceedings](https://proceedings.neurips.cc/paper_files/paper/2024/hash/5a7c947568c1b1328ccc5230172e1e7c-Abstract-Conference.html) and [OpenReview title search](https://api2.openreview.net/notes/search?term=Agentic%20Context%20Engineering%3A%20Evolving%20Contexts%20for%20Self-Improving%20Language%20Models&content=title), documented | Bibliography identifies first-listed authors | Three entries name second authors. The linked articles and stated NeurIPS 2024 and ICLR 2026 venues exist. | Use Yang et al. for SWE-agent, Zhang et al. for ACE and Liu et al. for Context as a Tool. |
| Low, A117,125 | Retrieve MCP, provenance, Crossref and DOI records below, documented and unverified | Primary work backs each prior-art assertion | Provenance for aggregates and structured fallback are supported. These sources alone do not establish privacy-preserving selective disclosure. Crossref identifies the LLM follow-up study. The publisher and repository returned 403 on full text, so results beyond its title remain unverified. | Define disclosure here as result selection and handle expansion. Cite a directly readable methods paper before claiming an efficacy result. |

## Cross-checks and scope

- **Deterministic offline, A8-34 and A140.** All 19 distinct GitHub tree, blob and line targets resolved via `git show <commit>:<path>` in the full clones, including both line ranges in the same proxy. `git ls-tree -r` returned 19 paths for ACP and 79 for Agentic. The former has prompts 00-07, a build contract, documentation and fixtures with three aircraft, 12 jobs, five summaries, one job lookup and four invalid cases. It contains no runnable client. The latter has five research notes, four agent declarations, four skills, ten steering files and seven hook JSON files. Reading both PDFs with `pdftotext` confirms shared themes and the illustrative 4.15 vs 6.19 cost arithmetic. The Power tree omits agent and hook configuration, the guide flags an unresolved tag, and `git tag` returned none. The CSV is header-only. The summarizer groups by variant, B combines steering and agents, D combines skills and hooks. The pinned static audit reproduced 6,538 always-included characters, 769 skill metadata characters and 11 files totaling 15,852 characters per agent. Ignore the auditor's derived token column. The pinned suite first hit a sandbox denial on the loopback socket and passed 61 with one PowerShell skip after permitting loopback.
- **Deterministic offline, A36-79 and A183-323.** Appendix A tests pure functions. The caps, 18 changed weekly totals, 12 cap-three collisions, 109-character projection, five expected outputs, ambiguous subsets, irrelevant-field perturbation, 4,142/829-character clamp and 39 changed plus three control edits agree. For the additional A60 claim, enumerate each ordered inclusive interval over eight distinct CC4 dates with an unrestricted or single-aircraft selector. The 144 selections collapse to 48 distinct ID sets. Each of the five published count/total pairs identifies one set in that restricted family. Arbitrary subsets still collide. Neither the January empty case nor controls reveal the wrong predicate on their own.
- **Documented and unverified, A14-16, A81-181, A325-327.** Source-level checks are below. Replaying Appendix B via the arXiv API returned six records dated December 10. Historical search activity, exact environments, accounts used and human reading histories remain unverified. Sections 5-8 are proposals. The illustrative reviewer break-even is (2 + 0.1 × 5) / 10 = 25%. The 12-task pilot, two repeats, quality margin and cost ratio are examples. The Kiro feature claims depend on client version, region and installed settings.
- **Scripted, B3-128 and B129-245.** The 32 × 200 fixture run reproduced 32/32, 2/32 and 32/32 evidence sufficiency at median 86,956.5, 8,696 and 723 disclosed characters, with one, one and three simulated interactions. Head loss is 30/32. Reported median character reductions round to 90.0% and 99.2%. The generator makes only one row critical and supplies component and severity before the schema call (`benchmark/evidence_budget.py` 245-275, 332-335, 360-376). No schema inference was tested. Selection ignores expected ID and digest, but the same function can read the contract. There is no hidden evaluator boundary. Manifest hashing uses compact sorted JSON internally, with pretty-printed artifact output. The receipt verifier regenerated 96 chains and 160 receipts, twice identically on the same interpreter. The trusted producer assumption is indispensable.
- **Documented and unverified, B247-392.** The suggested factors, incremental memory, code retrieval, stopping and ACP linkage are proposals. No evidence supports real-world preference, actual model behavior, savings or successful compaction. Tool Search defers definitions under client-specific settings. Its existence does not validate result compression. Historical citation-check dates and license review remain unverified.
- **Scripted, R3-48 and R50-99.** Totals reconcile to 52 assignments, 55 attempts and 35 accepted including two timeout-passable patches. Pending review contributes a range. One discordant pair among seven explains 14.29 percentage points. Zero covered assignments leaves credit cost unavailable. The 6/2 example exercises arithmetic only. Behavioral totals reproduce as counts of the programmed fields with the exceptions of meaning above. Cache and order counts are strata. Call, character and recovery summaries describe participant records. Two successful retries followed failed starts. The five controller rescues, one spoil and four failed compositions are scripted. No real review, randomized controller effect, human time, Kiro price, native baseline or independent validation follows. The stated adoption hold is warranted. The report contains no external links.

## Reproduction details

Run in the reviewed snapshot with `RUN` set to its completed offline run. The budget reproduction deliberately uses an archive so that regeneration cannot quietly replace the files being checked.

```sh
work=$(mktemp -d)
mkdir "$work/base" "$work/review"
git archive f5124f9 | tar x -C "$work/base"
git archive 8984fca | tar x -C "$work/review"
(cd "$work/base" && python3 benchmark/audit_context.py --path . && python3 -m pytest -q -rs)
(
  cd "$work/review" || exit 1
  python3 - <<'PY'
from pathlib import Path
script = Path("docs/research/evidence-budgeted-progressive-disclosure.md").read_text().split("```bash")[1].split("```")[0]
Path("budget.sh").write_text(script)
Path("verify.sh").write_text(script[script.rfind("python3"):])
PY
  cp benchmark/artifacts/evidence-budget.synthetic.json before.json
  sh verify.sh
  sh budget.sh
  diff -u before.json benchmark/artifacts/evidence-budget.synthetic.json
  sh budget.sh
  python3 - <<'PY'
from benchmark.evidence_budget import build_manifest
from pathlib import Path
Path(".kiro/settings/extra.json").write_text('{"mcpServers":{"bounded":{"disabled":true}}}')
print(build_manifest(".")["findings"])
Path(".kiro/hooks/review.json").write_text('{"hooks":[{"matcher":"@bounded/other"}]}')
print(build_manifest(".")["findings"])
PY
)
python3 - "$RUN/07-trial" <<'PY'
import json, sys
from pathlib import Path
from collections import Counter
p=Path(sys.argv[1])
A=json.loads((p/'assignments.json').read_text())
X=[json.loads(s) for s in (p/'attempts.jsonl').read_text().splitlines()]
G={g['attempt_id']:g for g in map(json.loads,(p/'grades.jsonl').read_text().splitlines())}
print(Counter((g['status'],g['verified_commitment']) for g in G.values()))
print(Counter((x['kind'],x['arm']) for x in X if x['family']=='acp' and G[x['attempt_id']]['checks']['grouping_correct'] is None))
print(Counter((x['grade_status'],x['reviewer_agreement'],G[x['attempt_id']]['checks']['blind_review']) for x in X if x['family']=='coding'))
print(Counter((x['kind'],G[x['attempt_id']]['checks']['fresh']) for x in X if x['family']=='acp'))
print(Counter((x['grade_status'],x['outcome'].get('repair_attempts')) for x in X))
PY
```

## Source register

All 51 distinct external citation URLs returned HTTP 200 via `curl -LsS`. The table also includes the withdrawal notice. Dates denote the cited version or page update where available. The 19 repository references above were read at the linked commits, dated December 9 and 12, 2026. The following search replays A327.

```sh
curl -LsS -G https://export.arxiv.org/api/query \
  --data-urlencode 'search_query=(ti:"coding agent" OR ti:"coding agents" OR ti:"software engineering agents" OR abs:"SWE-bench" OR ti:"Kiro") AND submittedDate:[202612100000 TO 202612122359]' \
  --data-urlencode 'max_results=25'
```

| Title and link | Date | Retrieved | Claim and scope | Evidence |
|---|---|---|---|---|
| [Specialize by Subtraction: Deployment-Specific Configuration of Coding Agents](https://arxiv.org/abs/2612.08852v1) | 2026-12-05 | 2026-12-13 | A34. Claude Code charges down 24.2% on 50 Terminal-Bench tasks, both 78% complete. Pro interval permits harm. | documented, arXiv |
| [FastContext: Training Efficient Repository Explorer for Coding Agents](https://arxiv.org/html/2606.14066v2) | 2026-06-17 | 2026-12-13 | A83. Historical v2 reports 9.96/17.72 turns, 46.5% tokens and the stated main/explorer accounting. Withdrawn, exclude from positive evidence. | documented, arXiv |
| [FastContext withdrawal](https://arxiv.org/abs/2606.14066v4) | 2026-06-30 | 2026-12-13 | Author cites product IP and reapproval. No inference about accuracy follows from withdrawal alone. | documented, arXiv notice |
| [Context Has a Price: Adding and Removing Context for LLM Coding Agents under Prefix Caching](https://arxiv.org/abs/2611.22238v1) | 2026-11-17 | 2026-12-13 | A83. Over 20,000 runs, 18-34% fewer reads/searches yet 33-42% greater modeled cost under a 0.1 cache tariff. Deletion can reverse sign. | documented, arXiv |
| [Six Pitfalls in Measuring the Cost of Coding Agents: Evidence from a Cross-provider Study of Code Mode](https://arxiv.org/html/2612.15434v1) | 2026-12-09 | 2026-12-13 | A85. Six models, five providers, three sign changes with intervals crossing zero, 3.4x cache effect, +54% per task vs +101% per solve and 23 amendments. Check replication by suite. | documented, arXiv |
| [Does Training-Free Delegation Improve Cost Efficiency in Multi-Agent Software Engineering Systems? An Empirical Study](https://arxiv.org/abs/2612.02273v1) | 2026-12-01 | 2026-12-13 | A87. Median reductions of 13.0-13.6% for resolution and 44.8-82.6% for review. One run per instance on samples of 100 each leaves the quality margin open. | documented, arXiv |
| [HarnessTax: How Much Does the Harness Matter for Coding Agents?](https://arxiv.org/abs/2612.05657v1) | 2026-12-03 | 2026-12-13 | A87. Codex subagents cost 3x on Terminal-Bench 2.0 without a corresponding success gain. | documented, arXiv |
| [Done, But Still Working: Anytime Evaluation of When Coding Agents Should Stop](https://arxiv.org/abs/2611.22901v1) | 2026-11-17 | 2026-12-13 | A87. Twice-passed stopping saved 23% in replay, noninferiority unresolved. | documented, arXiv |
| [Semantic Context Handoff with On-Demand Evidence for Long-Horizon Agents](https://arxiv.org/abs/2611.24357v1) | 2026-11-18 | 2026-12-13 | A89. Sparse semantic state with acknowledged evidence and revision-aware recovery. | documented, arXiv |
| [MemTrace: State-Consistent Memory for Long-Horizon Coding Agents](https://arxiv.org/abs/2610.04838v3) | 2026-10-10 | 2026-12-13 | A89. Checks remembered observations against repository state. | documented, arXiv |
| [Verified Experience and Shared Skills for Safe, Speedy, Self-Evolving Coding Agents](https://arxiv.org/html/2612.07455v1) | 2026-12-04 | 2026-12-13 | A89. Validated experience and shared skills, recurring-task gains. AppWorld 7/24 vs 11/24 with later baseline 12/24. | documented, arXiv |
| [VibeMemBench: Evaluating Memory Systems for Coding Agents on Real Repository Coding Tasks](https://arxiv.org/abs/2609.23570) | 2026-09-20 | 2026-12-13 | A89. Supplied evidence helped four of five solvers. Eleven of twelve retrieval pairs failed to improve. | documented, arXiv |
| [Assay: Claims That Decay With the Code. Content-Addressed Evidence Graphs for Accountable AI-Assisted Software Delivery](https://arxiv.org/abs/2609.36170) | 2026-09-28 | 2026-12-13 | A91. Digest-dependent claims, MCP interface and deterministic gate. | documented, arXiv |
| [Assurance Envelopes for Autonomous Coding Agents: Minimum-Cost Evidence for Software Change](https://arxiv.org/abs/2609.16302) | 2026-09-14 | 2026-12-13 | A91. Lowest-cost sufficient evidence under explicit obligations and inference graph. | documented, arXiv |
| [Reliability Must Be A Protocol-Level Requirement of the Agentic Web](https://arxiv.org/abs/2612.16953v1) | 2026-12-10 | 2026-12-13 | A91. Zero failed commitments relative to its execution oracle. Agent Contract Protocol differs from Agent Client Protocol. | documented, arXiv |
| [Evaluating Typed Per-Turn Supervision for Software-Engineering Agents](https://zenodo.org/records/23200782) | 2026-10-07 | 2026-12-13 | A93. 90 tasks, 69 primary pairs, 62.3% vs 55.1%, interval -4.3 to +18.8 pp. Shadow also higher on its available pairs. | documented, preprint |
| [Specification Portability Across LLM Development Agents: Cross-Agent Compatibility in Specification-Driven Software Migration](https://arxiv.org/abs/2608.21208v1) | 2026-08-21 | 2026-12-13 | A95. 1,802 migration scripts, Gemini direct syntax validity 2.33%, rewriting helped, retrieval on two frontiers. | documented, arXiv |
| [Spec2Repo: Benchmarking Coding Agents on Software Generation from Behavioral Specifications](https://arxiv.org/html/2612.13254v2) | 2026-12-09 | 2026-12-13 | A95. 150 tasks and 16,597 tests. 73.2% capability vs 8.7% whole-task success. Interactions matter. | documented, arXiv |
| [SWE-ABS: Adversarial Benchmark Strengthening Exposes Inflated Success Rates on Test-based Benchmark](https://arxiv.org/abs/2603.00520) | 2026-02-28 | 2026-12-13 | A97. Strengthened 251/500. Abstract 19.71% conflicts with full text 2,184/11,041. | documented, arXiv |
| [MergeReady-Bench: Evaluating and Improving Coding Agents Beyond Test Passing](https://arxiv.org/abs/2612.02506v1) | 2026-11-30 | 2026-12-13 | A97. 400 solved vs 172 merge-ready of 900. Minor requests matter. Maintainer validation remains open. | documented, arXiv |
| [Many SWE-bench-Passing PRs Would Not Be Merged into Main](https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/) | 2026-03-10 | 2026-12-13 | A97. Four maintainers, 95 tasks, 296 agent PRs, 47 controls. 68% control acceptance and roughly half of passing agent PRs rejected after adjustment. | documented, maintainer study |
| [Coding Agents (Don't) Adhere to Process Requirements](https://arxiv.org/abs/2612.12229v1) | 2026-12-08 | 2026-12-13 | A97. Four mini-SWE-agent models on 100 Pro tasks followed 38.4-52.5% of evaluated original rules. | documented, arXiv |
| [Measuring the Impact of Early-2025 AI on Experienced Open-Source Developer Productivity](https://arxiv.org/abs/2507.09089) | 2025-07-25 | 2026-12-13 | A99. 16 developers, 246 randomized tasks, 19% slowdown despite perceived gains. | documented, arXiv |
| [We are Changing our Developer Productivity Experiment Design](https://metr.org/blog/2026-02-24-uplift-update/) | 2026-02-24 | 2026-12-13 | A99. 57 developers, 800+ tasks, selection and parallel work complicate inference. | documented, study update |
| [Coding-Agent Benchmarks Should Match Their Users' Task Flows](https://arxiv.org/abs/2610.09633) | 2026-10-11 | 2026-12-13 | A99. 4,782 JetBrains sessions, long subset 33%. Staging 700 pilot tasks roughly doubled cost without stable resolution gain. | documented, arXiv |
| [Tools - Model Context Protocol](https://modelcontextprotocol.io/specification/2026-07-28/server/tools#structured-content) | 2026-07-28 | 2026-12-13 | A117. Structured results may carry any JSON, with serialized text recommended for compatibility. Schema conformity cannot prove truth. | documented, official docs |
| [Provenance for Aggregate Queries](https://arxiv.org/abs/1101.1110) | 2011-01-05 | 2026-12-13 | A117. Aggregate provenance algebra. Does not establish access control or privacy. | documented, arXiv |
| [Metamorphic Testing: A New Approach for Generating Next Test Cases](https://arxiv.org/abs/2002.12543) | 2020-02-28 | 2026-12-13 | A125. Generate follow-up tests via relations between executions. | documented, arXiv |
| [Towards metamorphic testing with LLM-based workflows: Metamorphic relation inference and follow-up test case generation](https://api.crossref.org/works/10.1016/j.infsof.2026.108150) | 2026-08 | 2026-12-13 | A125. Title documents LLM-assisted relation inference and follow-up generation as prior art only. | documented, Crossref metadata |
| [Specs](https://kiro.dev/docs/specs/) | 2026-11-15 | 2026-12-13 | A125,142. Specs and parallel tasks. Correctness property-based testing shown for IDE only. | documented, official docs |
| [Workflows](https://kiro.dev/docs/workflows/) | 2026-11-15 | 2026-12-13 | A133,142. Separate step contexts, reviewer, parallelism, loops and stop conditions. | documented, official docs |
| [Available models - Models](https://kiro.dev/docs/models/available-models/) | 2026-12-10 | 2026-12-13 | A131-133. Model-dependent availability and credit thresholds, including a Grok 4.7 breakpoint. | documented, official docs |
| [AWS GovCloud (US) models - Models](https://kiro.dev/docs/models/govcloud/) | 2026-11-20 | 2026-12-13 | A133,145. Region-specific model set excludes Auto. | documented, official docs |
| [ACP integrations](https://kiro.dev/docs/acp/) | 2026-12-08 | 2026-12-13 | A137. ACP connects a client to Kiro as an agent. | documented, official docs |
| [ACP client migration - Upgrade from CLI 2.x - CLI](https://kiro.dev/docs/cli/v3/acp-migration/) | 2026-12-08 | 2026-12-13 | A141,150. Both generations negotiate version 1. Inspect extensions and config options. Distinct context and turn metadata. | documented, official docs |
| [Hook triggers - Hooks](https://kiro.dev/docs/hooks/types/#pre-tool-use) | 2026-12-11 | 2026-12-13 | A143. CLI PreToolUse tab gives 2 for block and other errors as warning/allow. Source selectors supported. | documented, official docs |
| [Hook actions - Hooks](https://kiro.dev/docs/hooks/actions/) | 2026-12-08 | 2026-12-13 | A143. IDE Run Command action documents blocking for nonzero pre-tool exits. Check trigger and surface. | documented, official docs |
| [Compaction](https://kiro.dev/docs/compaction/) | 2026-12-08 | 2026-12-13 | A142. Automatic summarization across supported clients. Survival of particular obligations untested. | documented, official docs |
| [Billing](https://kiro.dev/docs/billing/) | 2026-11-01 | 2026-12-13 | A144. Kiro plan credits and allowances. Provider tariffs cannot reconstruct usage. | documented, official docs |
| [Slash commands - Commands and Reference](https://kiro.dev/docs/reference/slash-commands/) | 2026-12-10 | 2026-12-13 | A144. CLI /usage includes session credits from 3.1.0. Attribution still needs controlled sessions. | documented, official docs |
| [Kiro in AWS GovCloud (US) - AWS GovCloud (US)](https://docs.aws.amazon.com/govcloud-us/latest/UserGuide/govcloud-kiro.html) | undated | 2026-12-13 | A145. Standalone IDE and CLI available. Web and Autonomous Agent unavailable in GovCloud. | documented, official docs |
| [Prompt Turn - Agent Client Protocol](https://agentclientprotocol.com/protocol/v1/prompt-turn#cancellation) | undated | 2026-12-13 | A150. Cancellation permits late updates before terminal prompt response. | documented, official docs |
| [Can Coding Agents Build Search Engines?](https://arxiv.org/abs/2612.16984v1) | 2026-12-10 | 2026-12-13 | A327. 47 tasks, separate validation and private queries, retrieval quality and systems metrics. | documented, arXiv |
| [Beyond the Headers: Execution-Tested Hardware Documentation for Coding Agents](https://arxiv.org/abs/2612.16421v1) | 2026-12-10 | 2026-12-13 | A327. Comparable speed with tested static and interactive content. Kimi K3.1 cost per passing matrix kernel favors lookup. | documented, arXiv |
| [Harness Engineering for Agentic AI Coding Tools: An Exploratory Study](https://arxiv.org/abs/2602.14690) | 2026-06-30 | 2026-12-13 | B15,390. Multiple mechanisms across 2,853 GitHub repositories. | documented, arXiv |
| [SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering](https://arxiv.org/abs/2405.15793) | 2024-11-11 | 2026-12-13 | B15,369,386. Interface design, concise observations, feedback and guardrails. Yang first. | documented, arXiv |
| [Effective context engineering for AI agents](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents) | 2025-09-29 | 2026-12-13 | B17,385. Just-in-time retrieval and durable notes as context practices. | documented, practitioner guidance |
| [Context as a Tool: Context Management for Long-Horizon SWE-Agents](https://arxiv.org/abs/2512.22087) | 2025-12-26 | 2026-12-13 | B17,315,388. Stable semantics, condensed memory and high-fidelity recent interactions. Liu first. | documented, arXiv |
| [Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models](https://arxiv.org/abs/2510.04618) | 2026-03-29 | 2026-12-13 | B17,315,387. Incremental deltas address context collapse from rewrites. Zhang first, comments list ICLR 2026. | documented, arXiv |
| [ContextBench: A Benchmark for Context Retrieval in Coding Agents](https://arxiv.org/abs/2602.05892) | 2026-02-11 | 2026-12-13 | B19,389. Measures retrieval recall, precision, efficiency and gap between explored and used context. | documented, arXiv |
| [Tool search - MCP](https://kiro.dev/docs/mcp/tool-search/) | 2026-10-15 | 2026-12-13 | B21,226,383. Compact name/description index, deferred definitions, client-specific activation. | documented, official docs |
| [Custom agents](https://kiro.dev/docs/custom-agents/) | 2026-11-12 | 2026-12-13 | B384. Custom tools, resource selection and permissions. Documentation alone cannot validate installed selectors. | documented, official docs |
