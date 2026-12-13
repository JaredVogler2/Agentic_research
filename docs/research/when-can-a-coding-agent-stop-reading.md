# When can a coding agent stop reading?
## Evidence-preserving tool results and the cost of verified work in Kiro

**Technical research paper · 12 December 2026**

### Abstract

The best first experiment for these repositories is to change what a tool returns. A coding agent that needs to verify a claim can often work from a small, purpose-built result. A generic row or character cap can conceal exactly the information that decides the claim. We demonstrate the difference by running the bounded MCP proxy code from *Agentic_research* against the synthetic data from *ACP_test*. Among 18 single swaps of two rework-hour values that change the correct weekly total, 12 produce an identical visible response at a three-row cap. A 109-character projection containing the total and contributing IDs distinguishes all 18 from the original. A second experiment finds a wrong implementation that passes every published summary case, including its source IDs. One change to a contract-irrelevant field exposes it. A third shows how the proxy’s telemetry can record zero output reduction after an upstream page limit has already removed four fifths of the returned characters. A fourth shows why rechecking every previously cited row can still miss a newly eligible record.

These are reproducible properties of the supplied code and fixtures. The paper relates them to recent experiments on caching, delegation, specification transfer, and patch evaluation. It proposes a Kiro implementation with query-specific results, independent checks, and an explicit decision to expand evidence when the result cannot support the claim. The primary outcome for a live trial is credits per independently accepted task at a prespecified quality floor. Live Kiro performance and savings remain unmeasured.

### 1. Scope and method

The review covers the default branches at the commits below. We inventoried the tracked trees, inspected the original PDFs and their derived guidance, traced the build and configuration paths, read the benchmark, fixtures, tests and proxy implementation, and ran offline checks with Python. Generated Power files are derivatives of the configuration. The scope is these snapshots, including their documented opportunities. No production data, client account, paid model call, or deployed Kiro service was used. The local environment had no `kiro-cli` executable. Appendix A contains the principal experiment in runnable form. [ACP_test at fb6b0ed](https://github.com/JaredVogler2/ACP_test/tree/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d) · [Agentic_research at f5124f9](https://github.com/JaredVogler2/Agentic_research/tree/f5124f9dfc5c8858a8d20908f3017f6c03c3027d)

We searched SciSpace and the arXiv API for coding agents, software engineering agents, SWE-bench, cost, context, memory, routing, stopping, and verification. A second pass limited submissions to 1 November–12 December 2026 and checked recent results against primary records. We also consulted official Kiro, ACP, and AWS documentation and METR’s developer studies. Selection favored studies that change the choice of baseline, invalidate a proposed novelty claim, or supply an observable outcome. This is a targeted research review. Many December results are early preprints, some based on a single harness or task family. We distinguish local measurements, externally reported results, documented capabilities, and proposed experiments throughout.

### 2. What the repositories actually contribute

| Material reviewed | Usable contribution | Consequence for a new study |
|---|---|---|
| *ACP_test*, 19 tracked paths. Architecture, requirements/setup, protocol reference, troubleshooting, source register, build contract and prompts 00–07 | A reproducible plan for a simulated UI, deterministic MCP server, local Kiro connection, permissions, live execution evidence, handoff and optional hosting | There is no runnable ACP app in the snapshot. Build the read-only local route through stage 05 before measuring an agent. Simulation and direct MCP calls test different links in the chain. Hosting can wait. |
| Synthetic fixture and independent expectations | Three aircraft, 12 jobs, five valid summary queries, a single-job case and four invalid-input cases. A receipt and fresh process ID can identify a tool invocation | The expected values make a cheap evaluator possible. Public answers and correlations between fields also make it easy to pass for the wrong reason. |
| *Agentic_research*, 79 tracked files. Two PDFs, five research notes, implementation, configuration, distribution and measurement guides | The TypeSafe notes propose typed context decisions, selective reads, subagent handoffs and conditional instructions. Jev synthesizes those notes. Both discuss cache and handoff costs | These are one intellectual lineage. The Jev example of 4.15 versus 6.19 is illustrative price arithmetic. It supplies neither an independent replication nor a Kiro credit estimate. |
| Four custom agents, four skills, ten steering files and seven hook definitions | Concrete workload boundaries for GitLab review, Teradata, SQL Server and read-only review. Hooks can trigger local checks, scoped skills teach workflows, notes persist across compaction | Give each treatment the same tool capabilities when isolating the effect of representation. Fix agent selectors, resource loading and hook matchers for the proxy namespace. Keep the read-only data account as the actual access boundary. |
| Bounded stdio MCP proxy, fake upstream, tests | Executable interception point for argument clamping, row caps, aggregates, schema-only reads, spill files and character counts | `describe` can execute an upstream read. Count that cost. Bounded output, structured content and embedded text can convey different evidence. The aggregate covers fetched rows, which may already be paginated. |
| Installers, generated Power and config examples | Workspace deployment and drift checks can reproduce a treatment on another machine | The guide identifies an unresolved `v0.1.0` pin. Use the pinned local Python proxy for replication. The Power omits agents and hooks. Direct, proxied and Power tool names differ. Freeze the installed config digest. |
| Existing A/B/C/D plan, prompts, rubric, CSV and summarizer | A useful starting point for seeded MR review and read-only database questions, with missing fields preserved | The CSV has a header only. B combines steering and agent changes, D combines skills and hooks, and the summarizer groups by variant across tasks. Isolate effects, separate task scores and add actual patch work. |

[ACP build series](https://github.com/JaredVogler2/ACP_test/tree/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/prompt_build_series) · [ACP reference data](https://github.com/JaredVogler2/ACP_test/tree/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/reference) · [Implementation guide](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/docs/agent-implementation-guide.md) · [Original PDFs and derived guidance](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/docs/research/agent-harness-context-engineering.md) · [Measurement plan](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/docs/measurement-plan.md)

The repository’s static auditor counted 6,538 characters of always-included steering and 769 characters in skill names and descriptions. Each custom agent’s explicit file resources resolved to the same 11 files totaling 15,852 characters, including the README and all ten steering files. A role can therefore declare specialized tools and still reference broad instructions. Neither summing those numbers nor dividing by four establishes what a particular Kiro client loads, deduplicates, caches, or bills. To test this opportunity, narrow explicit file globs in one arm, preserve task-relevant instructions, record actual loading where observable, and compare omissions and completed-task cost. [Audit implementation](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/benchmark/audit_context.py) · [Reviewer resources](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/.kiro/agents/reviewer.json)

The original notes also propose chunk-level context scoring, cache-aware concatenation, persistent gotchas, tool discovery, sensitivity-aware model routing and sharing work across read-only agents. There are three different implementation costs here. Shorter steering, scoped skills and read-only roles can be tested with configuration alone. Shared retrieval and subgoal deduplication require an external cache or scheduler keyed to the authorized snapshot. Per-token cache placement and a learned in-loop model router require controls over the inference harness that ACP negotiation does not guarantee. A normalized handoff packet can be tested without any of those internals. For a deployment-specific tool-list baseline, *Specialize by Subtraction* reported 24.2% lower charges at the same 78% completion on 50 Terminal-Bench tasks, while its SWE-bench Pro cost interval included an increase. A role-specific tool list deserves a workload-matched trial before adding a router. [TypeSafe notes](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/Thoughts_on_a_TypeSafe_Coding_Agent.pdf) · [Jev synthesis](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/Jev-Engineering-for-Coding-Agents.pdf) · [Specialize by Subtraction](https://arxiv.org/abs/2612.08852v1)

### 3. Four reproducible findings

#### 3.1 A smaller response can preserve more evidence for a particular question

The question was “How many hours were charged to CC4 from December 1 through 7 inclusive, and which jobs contributed?” Six of the nine CC4 jobs are in that interval. The fixture gives **12.25 hours**. We took every unordered pair among the nine jobs and exchanged only their actual-hour values. This preserves the global value distribution, dates, identifiers and row order. Exactly 18 of the 36 swaps change the weekly sum, because one job is inside the week and one is outside. We compared the unchanged proxy’s rendered text for each modified fixture with its rendering of the original. The only removed text was the random path footer pointing to the private spill file. Opening that file is a separate retrieval action that can resolve the ambiguity. The proxy default is 20 rows. Smaller caps below are experimental interventions.

| Row cap | Original visible characters | Changed weekly answers with an identical visible response, out of 18 |
|---:|---:|---:|
| 1 | 614 | 18 |
| 2 | 817 | 15 |
| 3 | 1,020 | 12 |
| 4 | 1,221 | 8 |
| 6 | 1,635 | 6 |
| 8 | 2,040 | 2 |
| 10 | 2,456 | 1 |
| 12 (all rows) | 2,461 | 0 |
| Server-side weekly total and source IDs | 109 | 0 |

For example, swapping the 3 hours on December 8 for job J101-04 with the 4 hours on December 2 for J102-02 changes the weekly answer to **11.25**. At cap three the agent sees the same three rows and identical per-column statistics. Even a perfect reader cannot choose the correct sum from that text alone. At cap ten the original view is only five characters shorter than the full list and still has a collision. The 109-character projection answers this narrow question because the computation sees all authorized rows before projecting. It omits the per-aircraft breakdown, has no protocol or receipt overhead, and offers no general-purpose substitute for the data. It also assumes the computation is correct. Section 3.2 tests that assumption. [Proxy aggregation and bounding](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/proxy/kiro_mcp_proxy.py#L331-L443) · [Raw fixture](https://github.com/JaredVogler2/ACP_test/blob/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/reference/demo_jobs.json)

The transferable criterion is simple. Let V(x) be the information visible after a tool reduces a result and Q(x) the answer the task requires. If two admissible inputs x and y have V(x) = V(y) but Q(x) ≠ Q(y), that view cannot justify completing the task for both inputs. Finding one such pair refutes a sufficiency claim. Failing to find a pair in a finite search establishes only what was tested. The table counts collisions against one fixed original in one mutation family. The fractions are neither model error probabilities nor population estimates.

#### 3.2 The right answer, the right rows and the right implementation are different tests

We recomputed the five published cases. All match, with totals of 17.75, 12.25, 4.75, 2.25 and 0 hours over 9, 6, 2, 1 and 0 jobs respectively. Yet three of the 84 possible six-job subsets total 12.25 hours. Only one contains the correct source IDs. For the single-aircraft weekly query two distinct two-job subsets sum to 4.75. These alternatives demonstrate erroneous attribution that scalar checks would accept. We did not find an alternative matching row set obtainable simply by choosing a different valid contiguous date window and optional aircraft filter for those expected scalar pairs.

An independent defect survives even source-ID checks. A developer might write `planned_hours == 0` where the contract requires `charge_code == "CC4"`. Both predicates select exactly the same rows on the entire fixture, so all five existing summary examples accept the mistaken rule. Change just the planned hours on CC4 job J102-03 from zero to one. The correct weekly result still has six jobs and 12.25 hours. The mistaken rule returns five and 11.50. A receipt can attest that this faulty program ran. A second implementation of the stated rule or an independent metamorphic test, which checks what should stay constant after a controlled input change, is what distinguishes the two. [Tool contract](https://github.com/JaredVogler2/ACP_test/blob/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/prompt_build_series/02_demo_mcp_server.md) · [Published expectations](https://github.com/JaredVogler2/ACP_test/blob/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/reference/expected_results.json)

#### 3.3 A genuine reduction can be invisible to the cost counter

The fake upstream returns 100 rows and 4,142 text characters by default. The proxy inserts `per_page=20` before the request. The upstream returns 20 rows and 829 characters. The proxy then records **829 raw, 829 returned, truncated false**. The two payload lengths differ by 3,313 characters, about 80%. A dashboard based on raw minus returned would report zero. Both numbers describe the fetched page correctly. Neither measures total credits or the work needed to answer the user. A client that subsequently fetches every page may erase the apparent benefit. A client that silently treats page one as complete may look cheaper by returning a wrong answer. The distinction also matters for review tools where the decisive hunk is on a later page. [Proxy call path](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/proxy/kiro_mcp_proxy.py#L629-L676) · [Fake upstream](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/tests/proxy/fake_upstream.py#L38-L49)

#### 3.4 A fresh hash of yesterday’s rows can validate a stale answer

For a coding agent working with remote data, a Git commit identifies the code but says little about whether a remembered query result is still current. We tested four changes against the published summary structure. Each row in the table is a separate family of deterministic edits starting from the original fixture. “Old rows unchanged” means that fetching the original contributing IDs would return identical records. The first, second and fourth families use the all-CC4 query. The third uses the weekly query.

| One edit per trial | Trials | Same total | Same source IDs | Same complete summary | Old rows unchanged |
|---|---:|---:|---:|---:|---:|
| Rename one contributing job | 9 | 9 | 0 | 0 | 0 |
| Transfer a quarter hour between jobs on different aircraft | 27 | 27 | 27 | 0 | 0 |
| Move an excluded CC4 job into the selected week | 3 | 0 | 0 | 0 | 3 |
| Increase a CC3 job’s actual hours by a quarter hour | 3 | 3 | 3 | 3 | 3 |

Across the 39 deliberately answer-changing edits, checking only the grand total would accept the stale complete summary 36 times. A check on the old contributing rows misses all three cases where a new row enters the week. Conversely, a digest of the entire fixture changes on all three irrelevant controls and would trigger unnecessary revalidation. The implementation choice depends on what the source can guarantee. Use a consistent source snapshot for the first version. Later, if the database offers a reliable change feed, check whether insertions, deletions or updates can change membership in the query as well as values on the rows already selected. When those guarantees are unavailable, rerun the query. This example connects stale coding-agent memory to the database problem of previously unseen records becoming relevant. [Fixture and expected summary structure](https://github.com/JaredVogler2/ACP_test/tree/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/reference)

### 4. What recent research changes

**Retrieval and caching.** The historical FastContext v2 reported read/search activity at 9.96 of 17.72 tool turns and 46.5% of main-agent tokens in 300 GPT-5.4-high Mini-SWE-Agent trajectories on SWE-bench Multilingual. The authors [withdrew the paper](https://arxiv.org/abs/2606.14066v4) on June 30, 2026 over product IP issues. Exclude it from adoption evidence. The reported direct main-agent cost was $282.47. With the explorer it was $208.92, plus an estimated $4.52 for 22.58 million explorer tokens at an assumed serving price. A November study found the opposite direction under a different intervention. Over 20,000 open-model runs, preloading relevant code reduced reads and searches by 18–34% but raised modeled cost by 33–42% when cached input cost one tenth of fresh input. Removing older observations also changed from a saving to an expense under the discounted tariff. The agent can take more steps, and rewriting a prefix can destroy a discount. For Kiro, measure how often a compact answer avoids another turn, and how often it forces one. [FastContext, §§2 and B](https://arxiv.org/html/2606.14066v2) · [Context Has a Price](https://arxiv.org/abs/2611.22238v1)

**What a trustworthy cost comparison requires.** A 9 December study metered six models across five providers. Ignoring cache accounting reversed the estimated direction of a cost difference for three models, though the billed intervals in those comparisons included zero. Moving a cache breakpoint made the same matrix 3.4 times cheaper. On one model, a tool configuration appeared 54% dearer per attempted task and 101% dearer per solved task because it solved fewer. Two model-specific savings held under a counterbalanced rerun on one suite and did not appear on the other. The paper documents 23 amendments to its preregistration. Record actual units, randomize run order, and publish the failed runs alongside successes. [Six Pitfalls in Measuring the Cost of Coding Agents, full text](https://arxiv.org/html/2612.15434v1)

**When to delegate or stop.** With a fixed frontier orchestrator and cheap read-only delegates, one December study found median execution cost reductions of 13.0–13.6% on issue resolution and 44.8–82.6% on review. It used 100 instances per benchmark and one run per configuration. Its nonsignificant performance difference leaves the quality margin uncertain. In another study, enabling Codex subagents on Terminal-Bench 2.0 tripled cost without improving success. A stopping study estimated a 23% saving in retrospective replay by stopping after the same patch passed twice, without establishing quality noninferiority. These results motivate a test for *which unresolved obligation an additional worker or turn could decide*. The worker, its context, model call, returned evidence, and human integration time all belong in the bill. [Training-Free Delegation](https://arxiv.org/abs/2612.02273v1) · [HarnessTax](https://arxiv.org/abs/2612.05657v1) · [Done, But Still Working](https://arxiv.org/abs/2611.22901v1)

**Handoffs, skill learning and memory.** Semantic Context Handoff already separates compact state from addressable observations. MemTrace already checks recalled evidence against the current code. S-Code already promotes verified repairs into approved lessons and shared skills. Its largest gains occurred on recurring tasks. In its adapted AppWorld evaluation, memory solved 11/24, the original baseline 7/24, and a later baseline 12/24. VibeMemBench found that directly supplying verified experience helped four of five held-out solvers, while 11 of 12 memory-system/solver combinations failed to exceed matched memory-off performance on tasks selected for useful history. A Kiro memory trial can compare three arms spanning no memory, directly supplied relevant evidence, and evidence retrieved by the proposed mechanism. Their differences isolate the value of the information from the system’s ability to deliver it. [Semantic Context Handoff](https://arxiv.org/abs/2611.24357v1) · [MemTrace](https://arxiv.org/abs/2610.04838v3) · [S-Code](https://arxiv.org/html/2612.07455v1) · [VibeMemBench](https://arxiv.org/abs/2609.23570)

**Evidence selection and validation.** Assay binds claims to dependency digests, exposes an MCP server, and uses a deterministic merge gate. *Assurance Envelopes* already selects least-cost sets of evidence for typed obligations given a known inference graph. A 10 December preprint puts an execution oracle behind a commitment protocol and reports zero incorrect committed outputs under its oracle in controlled noise experiments. That paper’s “Agent Contract Protocol” is a different protocol from Kiro’s **Agent Client Protocol**. Measure coverage alongside conditional accuracy because abstaining on every difficult task makes an accuracy-on-commit statistic misleading. The opportunity here is to discover when a specific view is insufficient using paired inputs, expose that result through existing Kiro interfaces, and price the recovery. A priority claim for generic evidence graphs, memory handles, or deterministic verification would be untenable. [Assay](https://arxiv.org/abs/2609.36170) · [Assurance Envelopes](https://arxiv.org/abs/2609.16302) · [Protocol-level reliability](https://arxiv.org/abs/2612.16953v1)

**Typed supervision should earn its runtime cost.** An exploratory Jev supervisor study used 90 held-out SWE-bench Verified tasks. On the 69 complete active-versus-no-supervisor pairs, solve rates were 62.3% versus 55.1%. The paired difference had a 95% interval from −4.3 to +18.8 percentage points. A shadow condition that computed decisions without sending them also outscored no supervision on its own available pairs. Missing pairs, a single unseeded candidate and wide intervals limit inference. Log what a proposed Kiro controller *would* have done, then randomize whether to act. This can distinguish a good predictor of hard tasks from an intervention that actually improves them. [Typed supervision study and manuscript](https://zenodo.org/records/23200782)

**Specification portability and joint behavior.** In an Oracle-to-PostgreSQL study involving 1,802 scripts, Gemini’s direct consumption of Kiro-origin specifications yielded 2.33% SQL syntax validity in one tested configuration. Rewriting improved Gemini. Retrieval appeared on both Gemini’s and Copilot’s reported Pareto frontiers. This is specific evidence that handoff format can matter. It does not establish general superiority of any agent, and syntactic validity leaves semantic equivalence unanswered. Spec2Repo tested 150 greenfield tasks through public interfaces using 16,597 cases. The best model passed 73.2% of component capabilities and only 8.7% of whole tasks. Boundary interactions frequently failed. For Kiro specs, pair each important requirement with an observable consequence and test interactions, such as date filtering *together with* grouping and attribution. [Specification Portability](https://arxiv.org/abs/2608.21208v1) · [Spec2Repo, including its EARS requirements](https://arxiv.org/html/2612.13254v2)

**Correctness takes an independent observer.** SWE-ABS strengthened 50.2% of 500 SWE-bench Verified cases and rejected [2,184 of 11,041](https://arxiv.org/html/2603.00520) previously passing patches (19.78% by division, 19.71% in the abstract). MergeReady-Bench scored 400 of 900 attempts solved but only 172 merge-ready. Its judge was not validated against maintainers, and many requests were minor. In a separate blinded exercise, four maintainers reviewed 296 agent PRs and 47 originally merged human controls across 95 tasks. Roughly half of passing agent patches would not merge after adjustment for re-review noise. The historical human controls were accepted only 68% of the time. Use behavioral tests, blind review, control patches and adjudication. A process checklist deserves separate scoring. Four models using mini-SWE-agent exhibited only 38.4–52.5% average adherence to evaluated original process requirements on 100 tasks. [SWE-ABS](https://arxiv.org/abs/2603.00520) · [MergeReady-Bench](https://arxiv.org/abs/2612.02506v1) · [METR maintainer study](https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/) · [Process requirements](https://arxiv.org/abs/2612.12229v1)

**Developer time and deployment workload.** In METR’s randomized early-2025 study, 16 experienced developers took 19% longer with assistance on 246 tasks in familiar projects, despite perceiving a speedup. A February 2026 follow-up with 57 developers and over 800 tasks did not identify a reliable current speedup. Participant/task selection and concurrent work complicated attribution. Separately, a study collected 4,782 JetBrains sessions and examined the 33% with at least three user messages. It found diverse transitions between planning, questions, implementation and review in that subset. In its 700-task pilot, splitting work into sequential steps approximately doubled cost without a stable change in resolution. An eight-prompt build series is a sound reproducibility scaffold. Its prompts should not automatically become eight paid turns for every future bug. Report unattended time, active developer minutes, time to accepted result and interruptions separately. [METR randomized trial](https://arxiv.org/abs/2507.09089) · [METR follow-up](https://metr.org/blog/2026-02-24-uplift-update/) · [Task-flow study](https://arxiv.org/abs/2610.09633)

### 5. Three buildable research opportunities

#### A. Teach a tool which questions its compact result can answer

**First implementation.** Keep the existing raw and bounded tools as controls. Implement the already specified demo summary tool. Then add a distinct versioned MCP tool with a finite list of supported claims, initially weekly CC4 hours and source attribution. Compute over the full authorized selection, before display truncation. Return the normalized query, dataset revision, exactness/completeness, value, contributing row count, source IDs or a digest with an expansion handle, and fresh execution receipt. Check the declared output schema before rendering it. Preserve these fields when crossing the proxy and ACP boundary. An unsupported query or incomplete page returns an explicit partial result plus a supported next read. Avoid claiming completeness merely because a response has no next-page token unless the source guarantees that convention. An unrecognized query can use the original tool.

For a large MR, the comparable question might be “Which files changed and which required checks actually ran on this head?” A provider can answer from the immutable base/head diff and CI records. A claim like “there are no regressions” exceeds what those records establish. Return the observed checks, missing jobs and changed paths. For patch tasks, use the actual worktree diff, including new files, build inputs and toolchain versions. A stale head, changed fixture, missing dependency or unobserved check reopens the corresponding claim.

| Proposed field | Who supplies it | What it establishes |
|---|---|---|
| Tool, normalized arguments, dataset/commit and snapshot digest | Trusted adapter | Which question and input snapshot the result concerns |
| Value, units, coverage and contributing IDs/digest | Computation on the authorized source | What the operation returned over which scope |
| Process ID, receipt ID, invocation time and trace correlation | MCP server and ACP observer | Whether this run performed the claimed invocation |
| Oracle result and version | Separately maintained evaluator | Whether the output passed independent checks |
| Handle, permitted scope, expiration and expansion reason | Artifact store / adapter | How to inspect omitted evidence at the same snapshot |

Use a versioned object with constrained fields, a compatible serialized-text fallback, and separate optional handles. If the deployed client strips structured results, try the documented fallback, then mark a missing correlation as partial. A tool schema describes shape. It cannot attest to the meaning of a total. A source digest identifies a snapshot. It cannot certify a query or prove the rerun used the right business rule. Provenance for aggregates and selective disclosure have established precedents. The proposed research contribution is a library of **counterexamples to specific compression policies**, a defined recovery path, and evidence of the consequences on accepted tasks. [MCP tool result specification](https://modelcontextprotocol.io/specification/2026-07-28/server/tools#structured-content) · [Provenance for Aggregate Queries](https://arxiv.org/abs/1101.1110) · [ACP live proof requirements](https://github.com/JaredVogler2/ACP_test/blob/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/prompt_build_series/05_live_mcp_proof_and_configuration.md)

**Acceptance test.** On a private family of fixture variants, compare full evidence, fixed caps, the existing domain summary and the versioned wrapper with selective expansion. Vary row ordering, empty results, pagination, field correlations, missing receipts and stale handles independently. On supported queries require exact values and provenance. On unsupported queries score correct expansion, useful partial answers, and incorrect commitments separately. A projection that cannot beat the ordinary domain summary on quality-adjusted cost should remain a test utility.

#### B. Give Kiro specs tests that distinguish plausible implementations

**First implementation.** Read the relevant Kiro requirement and hand-author two transformations per business rule. One changes an irrelevant field and must preserve the result. The other changes a relevant field and must alter a specified output. Start with the planned-hours counterexample, then move a contributing record across an inclusive boundary and check both the total and the identified contribution. For a merge review, relocate a seeded finding to a later diff page, then remove it entirely in a clean twin. The finding should follow the evidence. For a coding task, add a newly created module used only on the second branch of a feature, and verify the public behavior of that branch. Keep the evaluator, holdout transformations and hidden answers outside the agent-visible checkout. Choose equivalence relations that follow from an explicit requirement. A changed outcome on a legitimately relevant field should never be classified as a regression by an invariance check.

Run cheap deterministic checks first. On failure, return the violated requirement and a minimal public example. Give the agent an explicit retry budget. Freeze the pre-repair and post-repair patches. After the trial, score both against the same never-exposed holdout oracle so a change in case difficulty cannot masquerade as improvement. Blind reviewers should accept alternative correct implementations. Contrast a Kiro-native spec, its compact behavioral obligations, and a different agent consuming each representation. This isolates transfer failure from an incorrect original specification. A successful intervention would increase detection of plausible wrong patches without imposing enough extra work to erase the quality gain. Metamorphic testing and LLM-generated follow-up cases are prior art. The new work is which specific Kiro contracts, handoffs and tool reductions the tests can discriminate at a given cost. [Foundational metamorphic testing](https://arxiv.org/abs/2002.12543) · [LLM-assisted metamorphic testing, Crossref record](https://api.crossref.org/works/10.1016/j.infsof.2026.108150) · [Kiro specs](https://kiro.dev/docs/specs/)

#### C. Spend the next turn where it can change the acceptance decision

**First implementation.** Start with a deterministic decision table recorded in shadow mode. Complete the turn when required evidence is current and independent checks pass. If exactly one answerable claim lacks a source or covers only part of the data, expand its handle or run its cheap verifier. If a finding needs independent judgment and the expected reduction in repair or review work exceeds the cost, invoke the read-only reviewer with the smallest sufficient packet. Escalate an unresolved interpretation of the specification to a human. A timeout, missing receipt or verifier disagreement must preserve an explicit unresolved state. This design can run at task boundaries in an external controller even if the installed client exposes no per-request model controls.

Estimate both the chance an optional action rescues a rejected result and the chance it spoils an acceptable one, using randomized development trials. Let G be the average downstream loss avoided per rescue, H the loss incurred per spoiled result, and c the full marginal cost including handoff, cache changes, waiting and re-reads. In comparable units, act when P(rescue) × G − P(spoil) × H exceeds c, subject to mandatory checks. For example, suppose a review costs 2 credits, a rescue saves 10, and spoiling the patch costs 5 more downstream. At a 10% spoil probability, the break-even rescue probability is 25%. Those numbers are illustrative. Never silently convert developer minutes into credits. Either value time explicitly under a disclosed rate or keep separate frontiers. Where a published pricing tier changes at a context threshold, test just above and below it and count recovery turns. The threshold can change with model, account, region or time.

A nearest baseline is Kiro’s native workflow with a reviewer and completion condition. Another is a fixed-cost single agent. Include shadow decisions and randomized action on eligible cases to estimate causal benefit. A controller that calls reviewers on difficult tasks can show worse raw outcomes even if it helps those tasks. Conversely, skipping every hard task can improve cost per completed task while abandoning users. Publish acceptance per assigned task, false-completion and abstention rates, and tail review time together. A useful stopping rule should move this frontier on unseen repositories. [Kiro workflows](https://kiro.dev/docs/workflows/) · [Kiro model availability](https://kiro.dev/docs/models/available-models/) · [GovCloud catalog](https://kiro.dev/docs/models/govcloud/)

### 6. Feasibility on Kiro

ACP connects a client to an agent. MCP connects an agent to tools and data. Implement the result projection and evidence expansion in an MCP service or proxy. Put turn recording and receipt correlation in the local ACP client. Put acceptance logic in an independent test runner. Kiro steering can explain the workflow and a skill can teach a model when to expand a result. Neither can force the upstream to compute over a complete snapshot. A client recording a green tool card cannot certify that the code passed an independent oracle. [ACP protocol reference in the repository](https://github.com/JaredVogler2/ACP_test/blob/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/docs/PROTOCOL_REFERENCE.md) · [Kiro ACP](https://kiro.dev/docs/acp/)

| Surface | First implementation step | Qualification |
|---|---|---|
| Local deterministic harness | Add fixtures and independent expected outcomes. Run the MCP service directly, including bad dates and missing IDs. Run the proxy separately and compare outputs. | The existing repository suite passed 61 tests with one PowerShell test skipped locally. Those tests use local fixtures and fake upstreams. |
| Local Kiro CLI via ACP | Negotiate wire version, inspect `initialize` capabilities, register update handlers before opening/loading the session, and correlate run, turn, tool and receipt. Keep one active turn per session during evaluation. | Both Kiro CLI generations can use ACP v1. V3 advertises options and extensions. Select model/effort only via advertised controls. A disconnected session may have performed the action. Mark its status uncertain until reconciled. |
| Kiro specs, skills and workflows | Use native specs and native workflow conditions as comparators. Scope the test skill to applicable tasks and measure the extra turns. | Native dependency scheduling, independent workflow steps, model selection and compaction are available in documented configurations. IDE property-based Correctness support and CLI execution of a supplied suite are different treatments. |
| Hooks | Test valid input, malformed input, successful action, intentional block and script failure against the installed client. Validate context loading after compaction. | The repository’s “any non-zero blocks” statement misses a client distinction. CLI V3 `PreToolUse` uses exit 2 to block. Other nonzero exits warn and allow. IDE behavior differs. Script unit tests alone cannot settle this. |
| Accounting | Record visible per-session CLI credits when supported. Record version, model, tier, context indicator and tool/turn totals. For a provider API, record actual charges and cache breakdown when available. | A context percentage is neither request-level token allocation nor a charge. Model API prices cannot reconstruct Kiro credits. Exclude missing cost observations from billed comparisons and disclose their count by treatment and outcome. |
| GovCloud or hosted UI | Run the local approved CLI first. Record the permitted model catalog in the region and use fixed permitted models as controls. | AWS lists standalone IDE/CLI in GovCloud. Managed Kiro Web and Autonomous Agent are unavailable there, and the GovCloud catalog excludes Auto. A local browser UI controlling a CLI is a different deployment. Keep app login, Kiro identity and downstream service identity distinct. |

[Kiro V3 ACP migration](https://kiro.dev/docs/cli/v3/acp-migration/) · [Kiro hooks](https://kiro.dev/docs/hooks/types/#pre-tool-use) · [Hook actions](https://kiro.dev/docs/hooks/actions/) · [Compaction](https://kiro.dev/docs/compaction/) · [Billing](https://kiro.dev/docs/billing/) · [CLI usage commands](https://kiro.dev/docs/reference/slash-commands/) · [AWS GovCloud Kiro guide](https://docs.aws.amazon.com/govcloud-us/latest/UserGuide/govcloud-kiro.html) · [GovCloud model catalog](https://kiro.dev/docs/models/govcloud/)

For a V3 local trial, check the approved binary and advertised `_meta.kiro.extensionMethods`. Where supported, observe `context_usage` and `turn_completion` through session updates. Correlate the terminal response to the original prompt. A cancellation request alone does not end the clock. Persist summaries, query scope and opaque handles with the correct owner and repository. Restrict dereferencing to that owner’s authorized context and retention period. If auth scope, branch, server configuration or data revision changes, revalidate the claim. Forward a permission request to the actual client and preserve its returned decision. A late or missing event must remain distinguishable from a rejected assertion. [Kiro migration guide](https://kiro.dev/docs/cli/v3/acp-migration/) · [ACP cancellation semantics](https://agentclientprotocol.com/protocol/v1/prompt-turn#cancellation)

### 7. A live experiment that could disprove the proposals

**Units and tasks.** Unit of assignment is a new session on an immutable task snapshot, or a predefined interactive sequence with a fixed script of user turns. Pair sessions by task, model, surface and snapshot. Include synthetic ACP queries and error handling, seeded GitLab reviews with clean controls and paginated diffs, read-only SQL tasks with independently computed exact results, and repository bug fixes or features graded with hidden public-interface tests and blind review. Add a small sequence that begins as a question, becomes an edit, and ends in review. Hold out entire repositories and transformation families. The supplied fixture is public and is suitable for development and diagnostics only.

**Conditions.** Start with a fixed model and direct tools. Compare ordinary domain summary, generic proxy, exact projection, and projection with selective expansion on identical authorized data. Give every arm the same independent final grading. Factor the presence of agent-visible metamorphic checks separately from the always-hidden grading suite. On workloads where all arms can solve the task, compare fixed verifier, shadow controller and active controller. Include native Kiro workflows, and commercial Auto where available, as deployment comparators. Keep those comparisons separate from the matched fixed-model causal estimate. Match the direct and proxy tool namespaces semantically so a missing tool cannot masquerade as a shorter, cheaper trajectory.

**Controls.** Freeze prompts, Kiro build, model identifier, provider/account region, task snapshot, fixture generator and time limits. Pin each arm’s tool schemas and resource digests. Record the intended differences in representation and hold the other capabilities constant. Randomize arm order inside blocks, separate or deliberately balance cache warming, and record concurrent activity. Pin DB snapshots and GitLab base/head commits. Fixtures for external services should replay immutable data. Hold constant credentials, permissions and human intervention rules. Capture review and grading time for every arm. If a client is updated mid-study, start a new stratum. When the implementation permits it, run independent cold and warm comparisons. Meter all delegates, retries, failed starts, recovery reads and second-chance repairs.

| Outcome | Definition and decision use |
|---|---|
| Primary quality | Fraction of **all assigned tasks** accepted under the independent oracle and, for patches, blind review. Report successful autonomous completion separately from a passable partial patch left at timeout. An unanswered task remains in the denominator. |
| Primary resource measure | Sum of credits across all assigned runs with complete accounting divided by accepted tasks in the same cohort. Its reciprocal is verified throughput per credit. If none are accepted the ratio is undefined. Disclose missing observations, compare coverage and bound sensitivity to missing costs before claiming savings. |
| Quality diagnostics | For query tasks, exact values, contributing IDs, per-group counts, errors, false commitments and abstention. For review, seeded recall, false positives on clean controls and citation correctness. For patches, hidden regression pass, blind acceptance and rework after first review. Keep intermediate process adherence separate. |
| Efficiency diagnostics | Median and 90th-percentile wall time and active author and reviewer minutes. Count calls and characters by stage, re-reads, expansions, stale evidence consumed and useful delegated findings. Keep provider dollars, Kiro credits and human minutes in separate columns. |
| Observable trace | Run/arm, request scope before and after clamping, page cursor, snapshot ID, coverage, raw/returned size, spill reads, oracle version, receipt status, finish/cancel reason, model, usage source and missingness. Record fingerprints or counts when raw content is unnecessary. |

**Inference and promotion.** Use a small pilot to estimate paired outcome discordance, costs, reviewer agreement and run-to-run variability. For example, 12 tasks per family and two repeats can debug the protocol. Demonstrating a small quality margin requires a separately powered study. Size the confirmatory holdout from the pilot for a prespecified paired noninferiority test. Use repeats within task and resample at the repository/task level and keep each pair together. Estimate confidence intervals for acceptance-rate difference and the ratio of aggregate credit costs per acceptance. Include a prespecified test for tail latency or human time if claiming those benefits. Publish paired differences by family, uncertainty intervals, sample sizes, arm order, failures, abstentions and exclusions. Avoid picking the best repeated run. A small study unable to resolve the margin yields an inconclusive outcome.

An example promotion rule, chosen here for illustration, is a lower 95% confidence bound above −2 percentage points for acceptance, an upper 95% bound below 0.90 for the new-to-baseline credit-per-acceptance ratio, and no material increase in human review time under a margin agreed before the trial. Require zero observed erroneous “verified” results in the deterministic held-out contract tests. For live outcomes, report the statistical upper bound on false verification even if none are observed. Define success against one primary baseline and handle extra comparisons separately. If the compact schema loses to the plain domain summary, keep the independent tests and retire the extra wrapper. If accounting is unavailable, publish the correctness and latency results and leave the cost hypothesis open.

### 8. Priorities and limits

| Order | Deliverable | What would justify the next investment |
|---|---|---|
| 1 | Independent verifier and counterexample suite for both repositories | Fixed examples and changed-data cases pass under the correct implementation. Wrong predicates, stale answers and partial pages are rejected for the expected reason. |
| 2 | Direct MCP summary, bounded proxy, and schema-preserving projection over the same snapshot | Ordinary summaries and projections remain faithful end to end. Every incomplete response has a usable recovery route. The instrument distinguishes request clamping from response truncation. |
| 3 | Local ACP recorder and Kiro canary, with native and direct controls | One fresh tool receipt correlates with the correct turn and independent outcome. A missing receipt, cancelled turn and stale snapshot produce distinguishable records. Usage coverage is sufficient for the intended comparisons. |
| 4 | Held-out trial of expansion, cross-agent spec handoff and optional reviewer | Quality-adjusted credit use improves relative to the strongest applicable baseline. Publish a negative or workload-specific result if the added machinery fails this test. |

The experiments here establish a concrete information-loss failure, defects that a fixed verifier and a row-based freshness check can miss, and a telemetry blind spot. Their magnitudes depend on a 12-row fixture, its row order, the version of Python’s JSON serialization, and deliberately chosen transformations. Real agents can recover from truncated views, make mistakes with complete views, or solve a task more cheaply using a built-in domain tool. Private review standards, cache schedules, model revisions and human preferences can change the economics. The next study could establish whether a particular recovery policy reduces credits per accepted task within a stated quality margin for a specified Kiro build, workload and pricing regime. The local results give a reason to run that study and the means to detect a misleading win.

### Appendix A. Reproduce the offline results

Use Python 3 and check out the two exact commits from section 1. Save the Python block below as `audit.py` outside the repositories, then run the commands from their common parent directory. The code imports only the pinned proxy and its fake upstream. It exercises their pure result-processing functions. It does not start the proxy transport or Kiro. The character comparison uses a list of all raw jobs, default JSON formatting, the proxy’s default character cap and the row caps shown. The operational summary tool proposed by *ACP_test* would receive its own trial arm.

~~~sh
git clone https://github.com/JaredVogler2/ACP_test.git
git -C ACP_test checkout --detach fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d
git clone https://github.com/JaredVogler2/Agentic_research.git
git -C Agentic_research checkout --detach f5124f9dfc5c8858a8d20908f3017f6c03c3027d
python3 audit.py ACP_test Agentic_research
python3 Agentic_research/benchmark/audit_context.py --path Agentic_research
~~~

~~~python
import itertools
import json
import runpy
import sys
import tempfile
from pathlib import Path

acp, agent = map(Path, sys.argv[1:])

def load(name):
    return json.loads((acp / "reference" / name).read_text())

jobs = load("demo_jobs.json")["jobs"]
cases = load("expected_results.json")["summaryCases"]
proxy = runpy.run_path(str(agent / "proxy/kiro_mcp_proxy.py"))
fake = runpy.run_path(str(agent / "tests/proxy/fake_upstream.py"))
policy = proxy["DEFAULT_POLICY"]

def select(rows, args, predicate):
    return [r for r in rows if predicate(r)
            and args.get("aircraft_id", r["aircraft_id"]) == r["aircraft_id"]
            and args.get("start_date", "") <= r["work_date"] <= args.get("end_date", "9999")]

def project(rows):
    return {"actual_hours": sum(r["actual_hours"] for r in rows),
            "source_job_ids": sorted(r["job_id"] for r in rows)}

def cc4(row):
    return row["charge_code"] == "CC4"

week = next(c for c in cases if c["caseId"] == "inclusive-week")["arguments"]

def weekly(rows):
    return project(select(rows, week, cc4))

for c in cases:
    e = c["expected"]
    chosen = select(jobs, c["arguments"], cc4)
    assert project(chosen) == {"actual_hours": e["total_actual_hours"],
                               "source_job_ids": e["source_job_ids"]}
    sets = itertools.combinations(filter(cc4, jobs), e["job_count"])
    compatible = [s for s in sets if project(s)["actual_hours"] == e["total_actual_hours"]]
    print(c["caseId"], len(compatible))

def mutant(row):
    return row["planned_hours"] == 0

assert all(cc4(r) == mutant(r) for r in jobs)
twin = [dict(r, planned_hours=1) if r["job_id"] == "J102-03" else r for r in jobs]
print("invariance check", weekly(twin), project(select(twin, week, mutant)))

with tempfile.TemporaryDirectory() as d:
    for cap in (1, 2, 3, 4, 6, 8, 10, 12):
        pol = dict(policy, max_rows=cap, spill_dir=d)
        def view(rows):
            text, _ = proxy["bound_text"](json.dumps(rows), pol)
            return text.split("; full output saved to ")[0]
        original = view(jobs)
        lost = total = 0
        indices = [i for i, r in enumerate(jobs) if cc4(r)]
        for i, j in itertools.combinations(indices, 2):
            rows = [r.copy() for r in jobs]
            rows[i]["actual_hours"], rows[j]["actual_hours"] = (
                rows[j]["actual_hours"], rows[i]["actual_hours"])
            if weekly(rows) != weekly(jobs):
                total += 1
                lost += view(rows) == original
        print("cap, visible chars, indistinguishable, changed", cap, len(original), lost, total)
print("projected chars", len(json.dumps(weekly(jobs))))
schema = next(t["inputSchema"] for t in fake["TOOLS"] if t["name"] == "list_items")
direct = fake["call"]("list_items", {})
print("direct text chars", len(direct["content"][0]["text"]))
args = proxy["clamp_args"]({}, policy, schema)
_, raw, returned, truncated = proxy["bound_result"](fake["call"]("list_items", args), policy)
print("args, input chars, output chars, truncated", args, raw, returned, truncated)

def complete(rows):
    selected = list(rows)
    result = project(selected)
    result["job_count"] = len(selected)
    result["by_aircraft"] = []
    for aircraft in sorted({row["aircraft_id"] for row in selected}):
        group = [row for row in selected if row["aircraft_id"] == aircraft]
        result["by_aircraft"].append({
            "aircraft_id": aircraft,
            "total_actual_hours": sum(row["actual_hours"] for row in group),
            "job_count": len(group),
        })
    return result

def compare(rows, args):
    before = select(jobs, args, cc4)
    after = select(rows, args, cc4)
    old, new = complete(before), complete(after)
    old_ids = set(old["source_job_ids"])
    old_rows_now = [r for r in rows if r["job_id"] in old_ids]
    return (old["actual_hours"] == new["actual_hours"],
            old["source_job_ids"] == new["source_job_ids"],
            old == new, before == old_rows_now)

for case in cases:
    actual = complete(select(jobs, case["arguments"], cc4))
    actual["total_actual_hours"] = actual.pop("actual_hours")
    assert actual == case["expected"]

groups = {"rename": [], "transfer": [], "enter": [], "irrelevant": []}
for i, job in enumerate(jobs):
    rows = [r.copy() for r in jobs]
    if cc4(job):
        rows[i]["job_id"] += "-replacement"
        groups["rename"].append(compare(rows, {}))
        if not select([job], week, cc4):
            rows[i] = dict(job, work_date="2026-12-04")
            groups["enter"].append(compare(rows, week))
    else:
        rows[i]["actual_hours"] += 0.25
        groups["irrelevant"].append(compare(rows, {}))
for i, j in itertools.combinations(range(len(jobs)), 2):
    a, b = jobs[i], jobs[j]
    if cc4(a) and cc4(b) and a["aircraft_id"] != b["aircraft_id"]:
        rows = [r.copy() for r in jobs]
        rows[i]["actual_hours"] -= 0.25
        rows[j]["actual_hours"] += 0.25
        groups["transfer"].append(compare(rows, {}))
for label, values in groups.items():
    print(label, len(values), [sum(column) for column in zip(*values)])
~~~

### Appendix B. Recency and interpretation of the source search

The final arXiv recency check used `(ti:"coding agent" OR ti:"coding agents" OR ti:"software engineering agents" OR abs:"SWE-bench" OR ti:"Kiro") AND submittedDate:[202612100000 TO 202612122359]`. The index returned six records, all dated 10 December. The protocol-level reliability paper is discussed in section 4. Two other papers reinforce the experimental design. *Can Coding Agents Build Search Engines?* separates public validation from private evaluation on 47 tasks and measures retrieval quality, latency and resources. *Beyond the Headers* distinguishes the effect of execution-tested content from its delivery mechanism. Static and interactive delivery produced comparable kernel speed in the reported setting, while interactive lookup cut weighted token cost per passing kernel for one model on matrix tasks. The analogous Kiro control supplies the exact same facts up front and on demand. Search indexes can lag, and this query omits literature using other terminology. [Search-Engine Bench](https://arxiv.org/abs/2612.16984v1) · [Beyond the Headers](https://arxiv.org/abs/2612.16421v1)
