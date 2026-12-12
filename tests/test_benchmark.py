"""Tests for benchmark/summarize.py and benchmark/audit_context.py. All fixtures are SYNTHETIC."""
import csv
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "benchmark", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


summarize = load("summarize")
audit = load("audit_context")


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["run_id", "variant", "credits_used", "tool_calls", "proxy_stats_file"])
        w.writeheader()
        w.writerows(rows)


def test_medians_and_missing(tmp_path):  # synthetic numbers
    p = tmp_path / "r.csv"
    write_csv(p, [
        {"run_id": "1", "variant": "A", "credits_used": "1", "tool_calls": "10", "proxy_stats_file": ""},
        {"run_id": "2", "variant": "A", "credits_used": "3", "tool_calls": "", "proxy_stats_file": ""},
        {"run_id": "3", "variant": "A", "credits_used": "2", "tool_calls": "20", "proxy_stats_file": ""},
    ])
    with open(p, newline="") as fh:
        s = summarize.summarize(list(csv.DictReader(fh)))
    g = s["A"]
    assert g["vals"]["credits_used"] == [1.0, 3.0, 2.0]
    assert g["missing"]["tool_calls"] == 1
    text = summarize.report(s)
    assert "median 2" in text
    assert "MISSING in 1 of 3" in text
    assert "below 5" in text


def test_empty_cells_never_filled(tmp_path):
    p = tmp_path / "r.csv"
    write_csv(p, [{"run_id": "1", "variant": "B", "credits_used": "", "tool_calls": "", "proxy_stats_file": ""}])
    with open(p, newline="") as fh:
        text = summarize.report(summarize.summarize(list(csv.DictReader(fh))))
    assert "n/a (no data)" in text


def test_proxy_stats(tmp_path):
    stats = tmp_path / "s.jsonl"
    stats.write_text(json.dumps({"raw_chars": 100, "returned_chars": 40}) + "\n" + "not json\n" +
                     json.dumps({"raw_chars": 50, "returned_chars": 50}) + "\n")
    p = tmp_path / "r.csv"
    write_csv(p, [
        {"run_id": "1", "variant": "C", "credits_used": "", "tool_calls": "", "proxy_stats_file": "s.jsonl"},
        {"run_id": "2", "variant": "C", "credits_used": "", "tool_calls": "", "proxy_stats_file": "gone.jsonl"},
    ])
    with open(p, newline="") as fh:
        g = summarize.summarize(list(csv.DictReader(fh)), str(tmp_path))["C"]
    assert g["proxy_raw"] == [150] and g["proxy_ret"] == [90]
    assert g["proxy_missing"] == 1


def test_template_header_matches_summarizer():
    with open(os.path.join(ROOT, "benchmark", "results.template.csv")) as fh:
        header = fh.readline().strip().split(",")
    for m in summarize.METRICS + ["variant", "proxy_stats_file"]:
        assert m in header


def make_kiro(tmp_path):  # synthetic config
    k = tmp_path / ".kiro"
    (k / "steering").mkdir(parents=True)
    (k / "skills" / "s1").mkdir(parents=True)
    (k / "agents").mkdir()
    (k / "steering" / "a.md").write_text("---\ninclusion: always\n---\n" + "x" * 100)
    (k / "steering" / "b.md").write_text("---\ninclusion: manual\n---\n" + "y" * 500)
    (k / "skills" / "s1" / "SKILL.md").write_text("---\nname: s1\ndescription: does things\n---\nbody body")
    (k / "agents" / "g.json").write_text(json.dumps({"resources": ["file://.kiro/steering/*.md", "skill://.kiro/skills/*/SKILL.md"]}))
    return k


def test_audit_counts(tmp_path):
    k = make_kiro(tmp_path)
    st = audit.audit_steering(str(k))
    assert sorted(r[3] for r in st) == [False, True]
    assert sum(r[2] for r in st if r[3]) > 100
    sk = audit.audit_skills(str(k))
    assert sk[0][1] == len("s1") + len("does things")
    ag = audit.audit_agents(str(k), str(tmp_path))
    assert ag[0][1] == 2


def test_audit_flags_over_limit(tmp_path, capsys):
    k = make_kiro(tmp_path)
    (k / "steering" / "big.md").write_text("---\ninclusion: always\n---\n" + "z" * 41000)
    assert audit.main(["--path", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "over the 40000 per-file warning" in out
    assert "ESTIMATES" in out


def test_audit_runs_on_repo(capsys):
    assert audit.main(["--path", ROOT]) == 0
    assert "Steering" in capsys.readouterr().out
