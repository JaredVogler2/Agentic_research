# 00 · Pin the experiment and build the harness entry point

Execute this prompt from the `Agentic_research` repository root. Read the [shared run contract](README.md) and the [paper’s methods and Appendix A](../when-can-a-coding-agent-stop-reading.md). Establish an executable baseline for another Kiro session to resume. Finish this stage without starting a live agent or enabling any external MCP service.

## Establish the source inputs

1. Inspect the current Git status, repository instructions, Python launcher, `benchmark/`, `proxy/`, and `tests/`. Preserve existing edits. Record the working revision, any relevant modified source files, and the available Python, pytest and Kiro CLI versions. An unavailable Kiro CLI is compatible with the offline project.
2. Resolve the paper from `Agentic_research` commit `7a1f4778e7804050a1893cf8daca3ade0ea257a0`. Pin the proxy and fake upstream baseline to `f5124f9dfc5c8858a8d20908f3017f6c03c3027d` in the same repository. Materialize just those two Python files under `.kiro-validation/sources/Agentic_research/`, preserving the paths `proxy/kiro_mcp_proxy.py` and `tests/proxy/fake_upstream.py`, using `git show <revision>:<path>` or an equivalent frozen checkout. Record their locations in the preflight manifest so stage 01 can run the old implementation after later changes.
3. Use a local checkout or fetch the public `JaredVogler2/ACP_test` repository at `fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d`. Place a read-only reference copy of the two JSON files at `$FIXTURES`, or set `$FIXTURES` to their directory in an existing pinned checkout. The build series in that repository describes an application to be built. Its fixture and expectations can run independently of that application. [ACP reference directory](https://github.com/JaredVogler2/ACP_test/tree/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/reference)
4. Verify the Git blob IDs below with `git hash-object <file>`. Record any mismatch while retaining the supplied file. Use the pinned source to recover the reference copy. If a pin cannot be obtained, record the exact unresolved input and leave replay blocked until the pinned source is available.

| Frozen file | Git blob ID |
|---|---|
| `proxy/kiro_mcp_proxy.py` | `db9666fd7512cdd23ae39f26caf37564f5a2fdb1` |
| `tests/proxy/fake_upstream.py` | `91b09e0874ae804d23990b12ede06d83983ad552` |
| `reference/demo_jobs.json` | `be0883ec2c26d20f432fccdb504ee08052283321` |
| `reference/expected_results.json` | `ef7583327b82a0461180e3c2c50e7ea37c43022a` |

## Build and exercise preflight

Create a small Python CLI under `benchmark/evidence/`. Start with `preflight` and standard argparse help. Reuse the repository’s Python conventions. Keep experiment data and generated reports out of version control by ignoring the root `.kiro-validation/` directory. Have preflight check the resolved files, compute digests, parse both JSON documents, cross-check dataset identity and count the actual rows and expected cases. Write a machine-readable `manifest.json` under `--out` with the resolved paths, hashes, source revisions, available tool versions and dataset inventory. The manifest must refer to the frozen copies even when the working proxy changes.

Run the existing local test suite before changing proxy behavior. Save the counts and reasons for any skips or pre-existing failures. Inspect test or environment errors and distinguish them from regressions introduced by your work. Take the Python code from Appendix A at the pinned paper revision, place it in the generated run directory, and run it against the corresponding frozen trees or file layout. With the default paths, pass `"$FIXTURES/.."` as the ACP repository root and `"$PWD/.kiro-validation/sources/Agentic_research"` as the research repository root. Save its output as an independent reference for the next stage. It exercises local functions and does not require accounts.

```sh
python3 -m pytest -q -rs
python3 -m benchmark.evidence --help
python3 -m benchmark.evidence preflight --fixtures "$FIXTURES" --out "$RUN/00-preflight"
```

## Acceptance and handoff

Confirm three aircraft, 12 jobs, nine CC4 jobs and five published summary cases. Check that a second preflight against the same files gives the same source digests. On a temporary copy, alter a fixture byte and verify preflight exits unsuccessfully with the mismatched filename. Restore by discarding the temporary test copy. Finally record the baseline test results, manifest, Appendix A run and absolute input paths in `$RUN/00-preflight/EVIDENCE.md`. Include the stage 01 command with the resolved inputs. A missing test dependency or skipped platform case must remain visible in the record.
