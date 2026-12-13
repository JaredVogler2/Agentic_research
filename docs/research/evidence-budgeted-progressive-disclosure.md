# Evidence-budgeted progressive disclosure for Kiro coding agents

> Historical result. The committed artifacts bind the original configuration and Python 3.11.15. The SQL guard changed after that run. Use the [pinned archival recipe](independent-review/CITATIONS.md#reproduction-details) to distinguish configuration drift from failed receipt verification. The selector gets the correct predicates as inputs.

## Abstract

Agentic coding efficiency is often reported as fewer tokens, fewer tools, or shorter prompts. Those measures are incomplete because an agent can become cheaper by losing the evidence needed to complete the task. This paper introduces an evidence-budgeted methodology for Kiro: minimize context and tool output subject to an explicit evidence-preservation constraint, then validate the result through a reproducible configuration manifest and hash-linked execution receipts.

The implementation adds a standard-library Python tool that inventories the repository's Kiro configuration and its example files separately, detects cross-file configuration inconsistencies, creates a path-independent canonical configuration digest, binds that digest into each experiment, runs deterministic disclosure experiments, and verifies complete regeneration plus anchored receipt chains. A synthetic study of 32 fixtures with 200 records each compared full disclosure, first-20 truncation, and schema-first filtered retrieval followed by exact evidence fetch. First-20 truncation reduced median disclosed characters by 90.0 percent but preserved required evidence in only 6.2 percent of fixtures. Progressive disclosure preserved required evidence in all fixtures while reducing median disclosed characters by 99.2 percent. It required three tool interactions instead of one.

These are mechanistic synthetic results, not claims about Kiro tokens, credits, or production task quality. The paper defines a controlled live-study design for testing those outcomes without confusing character reduction with model efficiency.

## 1. Motivation

Coding agents operate inside a harness composed of instructions, repository files, tools, permissions, hooks, memory, external services, and the feedback returned after each action. Recent work increasingly treats this harness as an experimental object rather than a fixed wrapper around a model.

The 2026 study [Harness Engineering for Agentic AI Coding Tools](https://arxiv.org/abs/2602.14690) identifies multiple repository-level configuration mechanisms across coding tools and analyzes their adoption in thousands of repositories. [SWE-agent](https://arxiv.org/abs/2405.15793) showed earlier that agent-computer interface design can materially change software-engineering performance without changing model weights. Its effective interfaces use concise actions, bounded observations, useful feedback, and guardrails.

Context is another part of that interface. [Anthropic's context-engineering guidance](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents) recommends keeping the smallest high-signal context that still supports the desired behavior, retrieving details just in time, and preserving durable state outside the active context. [Context as a Tool](https://arxiv.org/abs/2512.22087) organizes long-running work into stable task semantics, condensed long-term memory, and recent high-fidelity interactions. [Agentic Context Engineering](https://arxiv.org/abs/2510.04618) warns that repeated monolithic rewriting can erase useful details and proposes structured incremental context updates instead.

Evaluation is moving from final answer scoring toward process measurement. [ContextBench](https://arxiv.org/abs/2602.05892) measures context recall, precision, and efficiency across coding-agent trajectories, and reports a gap between context explored and context actually used. That finding motivates an evidence-centered efficiency measure: context is useful when it contains the facts needed to support a correct action or conclusion.

Kiro already performs progressive disclosure for MCP tool definitions. [Kiro Tool Search](https://kiro.dev/docs/mcp/tool-search/) keeps unused tool definitions out of requests, indexes compact names and descriptions, and loads complete definitions when needed. The remaining engineering problem is complementary: control the size and provenance of tool results after a tool has been selected.

## 2. Research questions

This work asks:

1. Can repository-level Kiro configuration be represented by a stable, secret-free digest suitable for controlled comparisons?
2. Can tool-result reduction preserve a task's required evidence rather than merely satisfy a character cap?
3. Can disclosure records be made tamper-evident without inserting instrumentation into model context?
4. When does progressive disclosure trade fewer characters for too many extra tool interactions?
5. In live Kiro runs, do mechanistic reductions produce lower credits or context use without lowering quality?

The implementation answers the first three questions locally. It provides a preregistered method for the final two.

## 3. Method

### 3.1 Treat harness configuration as experimental input

A variant name such as `optimized` is not enough to reproduce an agent run. The repository configuration manifest records non-example declarations and example files separately:

- Kiro agent, hook declaration and action script, MCP setting, skill, steering, proxy implementation, and proxy-policy files;
- the role, byte length, and SHA-256 digest of every file;
- direct MCP servers, proxy server names, and proxy upstreams;
- server selectors exposed to custom agents;
- MCP prefixes in permission rules;
- hook matchers;
- environment-variable names, never values;
- semantic consistency findings;
- a canonical digest over the complete manifest.

Results carrying different configuration digests should not be pooled unless that difference is the declared treatment. This turns configuration drift into a visible experimental variable.

The original snapshot raised a warning for an uncovered proxy. The current guard includes `@bounded`. The manifest warns that this server appears only in example settings. A declaration cannot prove runtime enforcement. Confirm deployed matchers and use read-only database credentials before connecting.

### 3.2 Define evidence before optimizing context

Each synthetic task has an evidence contract containing:

- the required record identifier;
- a digest of the required detailed evidence;
- task predicates visible to the retrieval policy;
- expected evidence kept private from the policy.

A run is evidence-sufficient only when the disclosed result includes the required record and the detailed evidence matches the precomputed digest. Returning a plausible summary or the correct identifier alone does not pass.

For source-code studies, the same pattern can use file path, symbol, and line-range digests. For database studies, it can use stable synthetic row IDs and independently calculated aggregates. For merge-request review, it can use seeded defects and exact locations.

### 3.3 Use progressive disclosure levels

The method describes disclosure as levels rather than a single binary choice:

| Level | Material disclosed |
|---|---|
| D0 | Tool name and compact description |
| D1 | Schema and query capabilities |
| D2 | Filtered identifiers, counts, or candidate summaries |
| D3 | Bounded rows or text |
| D4 | Exact evidence fetched by stable identifier |
| D5 | Full result or spill-file content |

The goal is not always to stop at the lowest level. The goal is to stop at the lowest level that satisfies the evidence contract and the task's safety constraints.

The implementation compares three policies:

- **Full disclosure:** return all records at D5.
- **Head truncation:** return the first 20 records at D3.
- **Progressive disclosure:** obtain schema at D1, execute a server-side filtered candidate query at D2, and fetch the exact matching record at D4.

The progressive policy sees the task's component and severity predicates. It does not see the hidden expected record ID or evidence digest.

### 3.4 Record disclosures outside model context

Every simulated tool interaction emits a receipt containing:

- run and variant identifiers;
- sequence number;
- disclosure event and level;
- argument and result digests;
- response characters before bounding and returned character counts;
- previous receipt hash;
- current receipt hash.

Receipts contain no raw arguments or results. The receipt stream remains outside model context, so instrumentation does not alter the treatment. The trusted experiment artifact binds the expected chain IDs, receipt counts, terminal hashes, complete receipt-stream digest, fixture-suite digest, and implementation hash. Verification against that artifact detects changed, missing, reordered, interleaved, or cross-run records.

These receipts are diagnostic integrity records. They are not cryptographic proof against a hostile process that controls both the data and the logger.

### 3.5 Separate mechanistic and live measurements

The offline implementation measures:

- serialized response characters before bounding and characters disclosed at the tool boundary;
- evidence-sufficiency rate;
- number of disclosure interactions;
- receipt-chain validity;
- configuration consistency.

It does not measure:

- source data scanned internally by the synthetic query;
- model input or output tokens;
- cached tokens;
- Kiro credits;
- context-window percentage;
- model reasoning quality;
- live Kiro tool-selection behavior.

A character count may be a useful input-volume proxy, but it must not be relabeled as token usage.

## 4. Implementation

### 4.1 Files

| File | Purpose |
|---|---|
| `benchmark/evidence_budget.py` | Manifest compiler, consistency checks, deterministic experiment, receipt writer, and verifier |
| `benchmark/artifacts/kiro-config-manifest.json` | Canonical repository configuration inventory, with non-example declarations and example files separated |
| `benchmark/artifacts/evidence-budget.synthetic.json` | Parameters, run-level metrics, summaries, and experiment digest |
| `benchmark/artifacts/evidence-budget.receipts.jsonl` | Hash-linked disclosure receipts |
| `docs/research/evidence-budgeted-findings.md` | Generated human-readable results |
| `docs/research/evidence-budgeted-progressive-disclosure.md` | This paper and live validation protocol |

The tool uses only the Python standard library. It does not contact Kiro, external MCP services, model providers, or production systems.

### 4.2 Reproduction

```bash
python3 benchmark/evidence_budget.py manifest \
  --path . \
  --output benchmark/artifacts/kiro-config-manifest.json

python3 benchmark/evidence_budget.py experiment \
  --seeds 32 \
  --rows 200 \
  --head-rows 20 \
  --output-json benchmark/artifacts/evidence-budget.synthetic.json \
  --output-receipts benchmark/artifacts/evidence-budget.receipts.jsonl \
  --output-markdown docs/research/evidence-budgeted-findings.md

python3 benchmark/evidence_budget.py verify-receipts \
  benchmark/artifacts/evidence-budget.receipts.jsonl \
  --experiment benchmark/artifacts/evidence-budget.synthetic.json \
  --findings docs/research/evidence-budgeted-findings.md \
  --manifest benchmark/artifacts/kiro-config-manifest.json
```

The fixture generator is deterministic. Each seed places one required critical record at a deterministic position and fills the remaining rows with synthetic distractors. The experiment digest binds the repository configuration digest, parameters, fixture and receipt-stream digests, expected chains, summaries, run metrics, the implementation hash, and Python version. Re-running with the same implementation, configuration, and Python version produces byte-identical generated artifacts.

### 4.3 Canonical manifest algorithm

1. Enumerate Kiro agents, hook declarations and action scripts, MCP settings, skills, steering files, the proxy implementation, and the example proxy policy.
2. Hash file bytes and record roles without copying file content into the manifest.
3. Parse JSON configurations and extract server names, tool selectors, permission prefixes, hook matchers, proxy upstreams, and environment-variable names.
4. Check that selectors and matchers resolve to declared servers.
5. Check the enabled proxy SQL guard declaration and duplicate direct-plus-proxy activation.
6. Serialize the manifest with sorted keys and compact separators.
7. Compute a SHA-256 digest over the manifest before adding the digest field.

The manifest cannot prove runtime configuration because user-level Kiro settings may also apply. Live experiments must record a runtime capability and tool inventory in addition to this static snapshot.

### 4.4 Receipt algorithm

For receipt `n`:

```text
body[n] = canonical JSON of run, variant, sequence, event,
          disclosure level, argument digest, result digest,
          character counts, and receipt_hash[n-1]

receipt_hash[n] = SHA256(body[n])
```

Verification starts from 64 zeroes, requires contiguous sequence numbers, recalculates each hash, and checks that a chain never changes run or variant identity. It also compares the complete stream with the experiment artifact: exact chain set, per-chain count and terminal hash, total count, stream digest, reconstructed fixture-suite digest, configuration digest, experiment digest, and implementation hash. Finally, it reruns the experiment from the recorded parameters and requires exact structured and serialized matches for the experiment JSON, receipt JSONL, generated findings Markdown, and standalone configuration manifest.

## 5. Synthetic results

The complete generated table appears in [evidence-budgeted-findings.md](evidence-budgeted-findings.md).

| Policy | Evidence preserved | Median disclosed characters | Median reduction vs full | Median interactions |
|---|---:|---:|---:|---:|
| Full disclosure | 32/32, 100.0% | 86,956.5 | 0.0% | 1 |
| First-20 truncation | 2/32, 6.2% | 8,696 | 90.0% | 1 |
| Schema, filtered candidates, exact fetch | 32/32, 100.0% | 723 | 99.2% | 3 |

All 96 expected run-level receipt chains, containing 160 receipts, passed artifact-anchored verification. This claim assumes the generated experiment artifact is trusted and unchanged.

### 5.1 Discovery: caps and evidence are independent properties

The first-20 policy was efficient by volume and poor by evidence. It discarded 90.0 percent of serialized characters but failed the evidence contract in 30 of 32 fixtures. A character cap therefore needs a separate recall or evidence-sufficiency measure.

This result is deterministic for the synthetic workload. It does not establish a universal failure rate for truncation.

### 5.2 Discovery: predicate pushdown changes the efficiency frontier

The progressive policy did more than truncate output. It moved selection to the server side, returned compact candidates, and retrieved full detail only for the selected record. This preserved evidence while transferring fewer characters than positional truncation.

The practical implication for Kiro MCP tools is to expose narrow operations such as:

- schema or capability description;
- count and aggregate queries;
- filtered identifier search;
- exact fetch by stable identifier;
- bounded neighborhood fetch for code or logs.

A generic list tool with a character cap cannot provide the same evidence guarantee.

### 5.3 Discovery: definition disclosure and result disclosure are separate controls

Kiro Tool Search defers full MCP tool definitions. The bounding proxy controls tool results. Combining them addresses two different context sources:

1. tool schemas before selection;
2. payloads after invocation.

Neither mechanism replaces the other. A small tool catalog can still return an enormous result, while a well-bounded result does not reduce a large preloaded schema catalog.

### 5.4 Discovery: context savings can become interaction overhead

The progressive policy used three interactions instead of one. On a live model, each round trip may consume time, credits, and additional reasoning context. Progressive disclosure is beneficial only if the value of reduced payload and improved precision exceeds this interaction overhead.

That tradeoff must be measured with live Kiro runs. The synthetic result establishes the mechanism but cannot choose the optimal stopping policy.

### 5.5 Discovery: harness drift is an efficiency confound

The manifest found that direct SQL tools and their proxied forms have different Kiro-visible server names. A benchmark can accidentally compare capability loss against context savings if custom-agent permissions or hook matchers recognize one path but not the other.

Configuration identity must therefore include semantic references, not just file hashes. A valid digest with unresolved selectors is reproducible but still invalid.

## 6. Kiro methodology

### 6.1 Before a live study

Require the following gate:

- static manifest has no errors;
- every treatment has a distinct documented configuration digest;
- prompts and fixtures have independent digests;
- all expected evidence remains outside the prompt;
- receipt verification passes;
- synthetic evidence sufficiency meets the declared floor;
- no treatment weakens authorization, secret protection, or write guards.

### 6.2 Experimental unit

One experimental unit is one fresh Kiro session executing one immutable task against one fixed repository or synthetic MCP fixture.

A block fixes:

- task and target revision;
- Kiro version and surface;
- model and reasoning setting where visible;
- account tier;
- effective capability set;
- prompt digest;
- fixture digest.

Within a block, run each variant in a seeded random order. Use at least five complete blocks for descriptive comparison, and choose a larger sample from the smallest effect worth detecting before making confirmatory claims.

### 6.3 Suggested factors

Test factors independently before bundling them:

| Factor | Control | Treatment |
|---|---|---|
| Steering placement | Long always-on context | Small invariant core plus conditional steering |
| Tool definition exposure | Preloaded definitions | Kiro Tool Search or task-scoped agent |
| Result disclosure | Full payload | Schema-first and targeted retrieval |
| Durable state | Raw transcript dependence | Structured milestone note |
| Tool scope | All connected tools | Role-specific custom agent |
| Safety | Same deterministic controls | Same deterministic controls |

Hooks and read-only credentials remain constant because safety is not an efficiency treatment.

### 6.4 Outcomes

Predeclare one primary cost outcome and one evidence or quality constraint.

Possible cost outcomes:

- Kiro credits used;
- context-window percentage at completion;
- wall-clock duration;
- tool interactions;
- proxy-returned characters.

Possible quality constraints:

- seeded defect recall;
- false-positive rate;
- exact source citation rate;
- tests passing;
- evidence-receipt coverage;
- task completion.

A treatment is more efficient only if it improves the primary cost outcome without violating the quality floor or safety controls.

### 6.5 Long-horizon context

For long tasks, structure durable state into:

1. fixed task intent and constraints;
2. completed milestones and validated decisions;
3. unresolved questions and known failures;
4. recent high-fidelity observations;
5. references to large artifacts rather than copied contents.

Update this state incrementally. Do not repeatedly rewrite the entire memory because details can disappear without a visible failure. Each update should identify the entries added, replaced, or retired, following the incremental direction explored by ACE and the structured workspace proposed by Context as a Tool.

## 7. Threats to validity

### Construct validity

Characters are not tokens, credits, or attention. Evidence sufficiency is not answer quality. Receipt integrity is not source truth. The implementation names each metric according to what it actually observes.

### Internal validity

The progressive policy receives structured query predicates. An agent might fail to derive those predicates from natural language. The synthetic study therefore tests the retrieval mechanism, not autonomous tool choice.

The target is unique and directly queryable. Real engineering evidence can be distributed across files, logs, tests, and tool calls. Later fixtures should include multi-source and contradictory evidence.

### External validity

Synthetic records do not reproduce source-code structure, GitLab pagination, database optimizer behavior, network latency, organization authentication, or Kiro model behavior. Results should not be generalized to production connectors until live validation is complete.

### Statistical validity

The experiment is deterministic. The 32 seeds vary evidence position and distractor content but do not represent independent production tasks. The percentages describe this fixture family only.

### Security validity

Hash-linked receipts detect accidental or post-hoc modification when the verifier trusts the producing code. They do not protect against a compromised producer. Receipts must avoid raw secrets, sensitive queries, and unrestricted business data.

## 8. Proposed extensions

### Evidence-preserving code retrieval

Build synthetic repositories with seeded defects and gold file-line spans. Compare full files, fixed windows, symbol retrieval, and search-followed-by-exact-range retrieval. Score evidence recall, distractor ratio, and patch success separately.

### Adaptive stopping

Use explicit escalation predicates such as missing identifiers, unresolved ambiguity, failed validation, or omitted-candidate counts. The agent can request more evidence only when one predicate is satisfied.

### Incremental playbook evolution

Represent reusable lessons as itemized entries with stable IDs, provenance, helpful or harmful counters, and last-validated revision. Curate entries through small deltas rather than monolithic rewrites. Validate each delta against fixed regression tasks before adding it to always-on or conditional Kiro steering.

### ACP-linked live receipts

The `ACP_test` design can correlate browser conversation, ACP session, turn, tool call, MCP process, and receipt identifiers. That would distinguish a correct final answer from an observed and independently matched Kiro-to-MCP execution.

### Tool-interface ablation

Measure concise specialized tools against broad general tools while holding model, task, and evidence constant. This follows SWE-agent's central result that interface design itself changes agent performance.

## 9. Conclusion

The practical efficiency objective for a coding agent is not minimum context. It is minimum context that preserves the evidence and controls needed to complete the task correctly.

The implementation makes that objective testable in Kiro-oriented workflows. It freezes harness configuration, measures what crosses the tool boundary, verifies disclosure records, and rejects character savings that discard required evidence. The synthetic experiment shows why positional truncation is an inadequate optimization target and why schema-first, predicate-driven retrieval is a stronger default for structured MCP services.

The next step is a controlled live Kiro study. Until that study is run, this repository can claim a reproducible mechanism and synthetic findings, but not lower Kiro credits, lower model tokens, or improved production coding quality.

## Sources

- [Kiro Tool Search](https://kiro.dev/docs/mcp/tool-search/), updated October 15, 2026.
- [Kiro custom agents](https://kiro.dev/docs/custom-agents/).
- [Anthropic, Effective context engineering for AI agents](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents).
- [Yang et al., Agent-Computer Interfaces Enable Automated Software Engineering](https://arxiv.org/abs/2405.15793), NeurIPS 2024.
- [Zhang et al., Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models](https://arxiv.org/abs/2510.04618), ICLR 2026.
- [Liu et al., Context as a Tool: Context Management for Long-Horizon SWE-Agents](https://arxiv.org/abs/2512.22087), 2025.
- [Li et al., ContextBench: A Benchmark for Context Retrieval in Coding Agents](https://arxiv.org/abs/2602.05892), 2026.
- [Galster et al., Harness Engineering for Agentic AI Coding Tools](https://arxiv.org/abs/2602.14690), 2026.

Content from web sources was rephrased for compliance with licensing restrictions. Sources and claims were checked on December 12, 2026.
