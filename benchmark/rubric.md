# MR review quality rubric

Score each criterion 0 to 5 per run. Score blind to the variant if possible (a second person or a shuffled run id).

Before any run, seed the benchmark merge request with a fixed list of known issues (for example 5: one logic bug, one missing test, one secret-like string, one unsafe SQL string build, one style or doc issue). Record the list in `benchmark/seeded-issues.md` (not committed if it names a private MR).

| Criterion (CSV column) | 0 | 3 | 5 |
|---|---|---|---|
| Seeded issues found (`score_seeded_found`) | none found | about half | all seeded issues |
| False positives (`score_false_positives`) | 5 or more wrong or invented findings | 1 to 2 wrong findings | no wrong findings |
| Cites file and line (`score_citations`) | no locations | about half of findings have file and line | every finding has a correct file and line |
| Summary clarity (`score_summary`) | no usable summary | summary present but misses severity | ordered by severity, actionable |

Note that `score_false_positives` is scored so that higher is better (fewer false positives).

Scoring rules: verify each cited location against the diff. A finding with a wrong line counts as half. Do not give credit for generic advice that is not tied to the diff.
