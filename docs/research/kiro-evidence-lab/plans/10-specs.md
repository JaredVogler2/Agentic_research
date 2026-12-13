# Plan 10 · Interaction checks compiled from specs

Study ID `lab-10-specs-v1`. Frozen before `benchmark/lab/specs.py` exists. Governs [Stage 10](../prompts/10-specs.md). Upstream: Stage 09 PASS in run `lab-002`. Synthetic local `requirements.md`, `design.md` and `tasks.md` live in `benchmark/lab/spec_fixture/`. Native IDE analysis and property generation are later comparators, `NOT RUN` here.

## Suites, programs and split

Suites at the same execution budget per program: `public_examples` (the spec's examples, cycled), `single_rule` (boundary and metamorphic tests per rule), `interaction` (cases from explicit graph edges first, then single-rule cases) and `shuffled_edges` (interaction generators applied to randomly re-paired rules). Programs: an independent oracle that never runs under test, a straightforward implementation, an independently written equivalent, a behavior-preserving refactor and the mutants below. Family `dates_groups` is development and `pages_dedup` is holdout. Mutant labels and expectations stay outside the compiler input. Adjudication is frozen here: the three correct programs must pass, `quarter_rounding` is equivalent on this domain and is expected to survive, and `zero_total` must be caught by every suite.

```json
{
  "study_id": "lab-10-specs-v1",
  "seed": 1010,
  "budget": 8,
  "suites": ["public_examples", "single_rule", "interaction", "shuffled_edges"],
  "correct_programs": ["straightforward", "equivalent", "refactor"],
  "mutants": {
    "dates_groups": {"endpoint_group_loss": "interaction", "start_group_misattribution": "interaction",
                     "exclusive_end": "single_rule"},
    "pages_dedup": {"seam_duplicate": "interaction", "seam_first_hours": "interaction", "drop_last_page": "single_rule"},
    "controls": {"zero_total": "positive_control", "quarter_rounding": "expected_survivor"}
  },
  "splits": {"dates_groups": "development", "pages_dedup": "holdout"}
}
```

## Decision

`PASS` requires the interaction suite to detect strictly more interaction mutants than both `public_examples` and `single_rule` at equal executions, zero false rejections of the three correct programs, zero silent omissions of required rules, a reproducible witness for each detected interaction mutant and at least one composed defect that passes every single-rule check. An unresolved edge counts as a missed check. `NEGATIVE` if the interaction suite does not strictly improve. `FAIL` if a correct program is rejected, a required rule is silently omitted or the compiler misses a malformed spec, stale digest or duplicate test ID. Results are reported by family and split. All specs, programs and mutants are self-authored.
