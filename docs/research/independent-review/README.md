# Independent evidence review

Read the [review](REVIEW.md), [claims register](CITATIONS.md), [research](RESEARCH.md), [candidate decisions](TECHNIQUES.md), [preregistration](PREREGISTRATION.md) and [results](RESULTS.md). The [audit plan](AUDIT-PLAN.md) predates the baseline reproduction.

## Reproduce

Use a fresh POSIX checkout with Python 3.11+ and pytest. Run the following from the parent directory. For the original baseline replace the switch line with `git switch --detach 8984fca`. Use separate checkouts for baseline and branch, and a fresh run root every time. The original snapshot has no local integrity index or adversarial tests.

~~~sh
git clone https://github.com/JaredVogler2/Agentic_research.git
git clone https://github.com/JaredVogler2/ACP_test.git
git -C ACP_test switch --detach fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d
cd Agentic_research
git switch review/independent-evidence
set -eu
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
export RUN="$PWD/.kiro-validation/review"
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
python3 -m benchmark.evidence publish --report-dir "$RUN/08-report" --fixtures "$FIXTURES" --trial-dir "$RUN/07-trial" --run-root "$RUN" --out docs/research/validation-results
python3 -m pytest -q -rs
sha256sum "$RUN"/07-trial/*.json*
git diff --exit-code -- docs/research/validation-results
~~~

Branch only, in the same shell. The tamper script tests copies. To observe the old failures, run the same script by its path in the branch checkout with the original checkout as working directory and PYTHONPATH set to dot. A failed assertion is expected on that baseline. The suite needs loopback for a local proxy test. No external service or Kiro is required.

~~~sh
PYTHONPATH=. python3 tests/test_evidence_integrity.py "$FIXTURES" "$RUN"
python3 installers/build_power.py --check
git diff --name-only -z acbec55 HEAD | xargs -0 python3 .kiro/hooks/scripts/validate_config.py
~~~

The private index lives outside the run directory. Reproduce on the same checkout with trusted execution. Published reports omit local paths and sensitive payloads. The separately pinned budget experiment has its own [archival recipe](CITATIONS.md).
