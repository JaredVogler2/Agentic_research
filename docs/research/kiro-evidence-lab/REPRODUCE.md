# Reproduce the paper

Use the lab branch or its merged commit with full Git history. Start at the repository root. Use Python 3.11+ with pytest, local process creation, access to loopback for the existing proxy test and a POSIX shell. Supply the sibling ACP_test checkout containing fb6b0ed. No Kiro process, sign-in, remote database or additional language model is required. The paper ran with Python 3.12.14 and pytest 9.2.0. Treat the checkout, execution and private control records as trusted.

## Clean run

Use a new run root. The following script stops on a preexisting run. It assumes the pinned source scratch directory is either absent or dedicated to this known fixture. Inspect existing local work before writing. Reproduce on an isolated checkout with no unrelated edits. The integrated publisher recomputes the paper through `tests/review/paper.py`. A passing Stage 08 is a prerequisite for release and does not determine whether the new hypotheses pass.

~~~sh
set -eu
export RUN="$PWD/.kiro-validation/paper-replay"
test ! -e "$RUN"
mkdir -p .kiro-validation/sources/Agentic_research/proxy \
         .kiro-validation/sources/Agentic_research/tests/proxy \
         .kiro-validation/sources/ACP_test/reference
for f in proxy/kiro_mcp_proxy.py tests/proxy/fake_upstream.py; do
  git show f5124f9dfc5c8858a8d20908f3017f6c03c3027d:$f > ".kiro-validation/sources/Agentic_research/$f"
done
for f in demo_jobs.json expected_results.json; do
  git -C ../ACP_test show fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d:reference/$f > ".kiro-validation/sources/ACP_test/reference/$f"
done
export FIXTURES="$PWD/.kiro-validation/sources/ACP_test/reference"
mkdir -p "$RUN/00-preflight"
git show 7a1f4778e7804050a1893cf8daca3ade0ea257a0:docs/research/when-can-a-coding-agent-stop-reading.md \
  | python3 -c 'import sys; t=sys.stdin.read().split("### Appendix A",1)[1]; print(t.split("~~~python",1)[1].split("~~~",1)[0].strip())' \
  > "$RUN/00-preflight/appendix_a.py"
python3 "$RUN/00-preflight/appendix_a.py" "$PWD/.kiro-validation/sources/ACP_test" "$PWD/.kiro-validation/sources/Agentic_research"
python3 -m benchmark.evidence preflight --fixtures "$FIXTURES" --out "$RUN/00-preflight"
python3 -m benchmark.evidence replay --fixtures "$FIXTURES" --out "$RUN/01-replay"
python3 -m benchmark.evidence verify --fixtures "$FIXTURES" --out "$RUN/02-verify"
python3 -m benchmark.evidence views --fixtures "$FIXTURES" --out "$RUN/03-views"
python3 -m benchmark.evidence metering --fixtures "$FIXTURES" --out "$RUN/04-metering"
python3 -m benchmark.evidence canary --fixtures "$FIXTURES" --out "$RUN/05-canary"
python3 -m benchmark.evidence controller --fixtures "$FIXTURES" --out "$RUN/06-controller" --run-root "$RUN"
python3 -m benchmark.evidence trial --fixtures "$FIXTURES" --out "$RUN/07-trial"
python3 -m benchmark.evidence report --fixtures "$FIXTURES" --trial-dir "$RUN/07-trial" --out "$RUN/08-report" --run-root "$RUN"
python3 -m benchmark.evidence publish --report-dir "$RUN/08-report" --fixtures "$FIXTURES" --trial-dir "$RUN/07-trial" --run-root "$RUN" --out docs/research/validation-results --comparison-out docs/research/independent-review --paper-out docs/research/kiro-evidence-lab/paper
PYTHONPATH=. python3 tests/test_evidence_integrity.py "$FIXTURES" "$RUN"
python3 -m pytest -q -rs
python3 installers/build_power.py --check
git diff --exit-code -- docs/research/validation-results docs/research/independent-review/comparison.json docs/research/kiro-evidence-lab/paper/paper.json
~~~

For rapid local diagnosis without publication, run `PYTHONPATH=. python3 tests/review/paper.py`. It emits a single JSON object on stdout. The raw source selectors and paths are private. All reported tasks are synthetic. The SHA-256 inventory includes the harness sources so a later code change can change the published bytes even when the scores remain equal. Evaluate historical versions on the original checkout.

## Typeset and inspect

Use pdfLaTeX with the LaTeX recommended packages, Palatino, Helvetica, Latin Modern, microtype, booktabs and PGF/TikZ. Run from the repository root. The two-pass build uses a temporary directory and writes the PDF next to the source. Changes across TeX distributions can alter bytes or pagination. Check for eight pages and compare each figure and table with paper.json before releasing a revision.

~~~sh
sh docs/research/kiro-evidence-lab/paper/build.sh
pdfinfo docs/research/kiro-evidence-lab/paper/evidence.pdf
pdftotext -layout docs/research/kiro-evidence-lab/paper/evidence.pdf - | head -24
~~~

## Interpretation

- `warehouse.views` contains the counts for Table 1. `warehouse.arms` gives Table 2. `warehouse.subset_results` retains every subset, including losing subsets.
- `transfer` gives Figure 2. A selective early stop is scored against the changed answer even when no extra call occurred.
- `imports.local` and `imports.routes` supply Tables 3 and 4. Each error condition is deliberately injected. A matched disposition means the receiving harness classified that condition correctly.
- `freshness.original` and `freshness.new` give Table 5. Each `by_kind` object shows under which workload a method wins or loses.
- This paper's original and follow-up decisions are in [PROTOCOL.md](PROTOCOL.md) and [SHIFT.md](SHIFT.md). For the earlier audit see [the review](../independent-review/REVIEW.md). No pre-existing holdout became independent through reuse.

## Verification record

On 2026-12-13 the initial shell recipe stopped after Stage 08 because a second fresh-root assertion ran after creation. The corrected recipe at 4db7ba6 ran from a new root and produced an empty diff for both earlier publications and the paper JSON. All 12 altered bundles were refused and the unchanged control published. Recomputing the JSON with PYTHONHASHSEED=739 also matched. The full suite passed 245 tests, skipped the PowerShell installer because pwsh was absent and emitted one third-party AnyIO deprecation warning. The Power drift check passed. Poppler and Ghostscript read all eight pages.

For prompt quality control we checked local links, command syntax and stage ordering. A separate Draft 2020-12 schema check accepted 15 example summaries and rejected 75 malformed examples. Those are format tests only. No Kiro participant executed the prompt series.

The published source inventory covers the historical Python modules, including the CLI and publisher. Stage 14 will change these two source files. Preserve the original JSON and archived code revision. In the new implementation keep the historical byte-for-byte comparison running in a clean checkout at the paper revision and separately assert that the new CLI reproduces every score. Record the two distinct source digests. Do not silently refresh historical scores to absorb implementation drift.

After Stage 14 (run `lab-002`) only the CLI changed. `benchmark/evidence/publication.py` is unchanged. The `benchmark/evidence/__main__.py` digest was `cf03da5df658c8f068bc71bb924a4a7474703c10ef2d674fe6564772c26ace98` at the paper revision and is `2c095dedce8af6e970d910ca4e66b7982290793f8eeed6239e8b2a15342093e5` with `--lab-run-root`. `tests/test_evidence_paper.py` recomputes `paper.json` byte for byte from a clean extract of paper revision `b8a67ace4a2f7945448a6043bb35df641b88977d`. A separate test checks that the current CLI reproduces every score and that only this one source digest differs. `paper.json` is unchanged.
