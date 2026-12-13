"""Check both the reproducible study and the future prompt handoff."""

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from benchmark.evidence.publication import publish_comparisons


LAB = Path(__file__).resolve().parents[1] / "docs/research/kiro-evidence-lab"
PAPER = LAB / "paper"


def test_publication_and_paper_findings(tmp_path):
    report = publish_comparisons(tmp_path, paper=True)
    assert report.read_bytes() == (PAPER / "paper.json").read_bytes()
    results = json.loads(report.read_text())
    views = results["warehouse"]
    assert views["views"]["contributors"]["best_correct"] == 25
    assert views["views"]["ids-total"]["certain"] == 35
    assert views["sufficient"] == 24 and views["subsets"] == 64
    assert views["selected"] == ["east", "ids", "west"]
    assert views["combined_limits"]["conflicts"] == 0
    assert views["arms"]["selective"]["calls"] == 127
    assert [views["arms"][k]["bytes"] for k in ("plain", "compiled", "selective")] == [3701, 3052, 2864]
    assert results["transfer"]["selective"]["early_errors"] == 72
    assert results["transfer"]["compiled"]["correct"] == 216
    assert results["imports"]["passed"]
    assert results["imports"]["local"]["direct_importers"]["optimal_correct"] == 49
    new = results["freshness"]["new"]["arms"]
    assert new["revision"]["images"] - new["adaptive"]["images"] == 246


def test_handoff_registry_commands_links_and_examples():
    schema = json.loads((LAB / "summary.schema.json").read_text())
    stages = schema["properties"]["stage"]["enum"]
    prompts = sorted((LAB / "prompts").glob("*.md"))
    assert [p.stem for p in prompts] == stages
    for i, path in enumerate(prompts):
        label, slug = path.stem.split("-", 1)
        text = path.read_text()
        assert int(label) == i
        assert f'python3 -m benchmark.lab {slug} --run-root "$LAB_RUN"' in text
        assert "summary.json" in text and "EVIDENCE.md" in text
        assert path.name in (LAB / "README.md").read_text()
    for path in LAB.rglob("*.md"):
        text = path.read_text()
        for link in re.findall(r'\]\(([^)\s]+)\)', text):
            if "://" not in link:
                assert (path.parent / link.split("#")[0]).exists(), (path, link)
        for fence, language, block in re.findall(r'^(~~~|```)(sh|json)\n(.*?)^\1$', text, re.M | re.S):
            if language == "json":
                json.loads(block)
            elif shutil.which("sh"):
                subprocess.run(["sh", "-n"], input=block, text=True, check=True)


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="requires Poppler for PDF checks")
def test_rendered_pdf():
    text = subprocess.check_output(["pdftotext", "-layout", PAPER / "evidence.pdf", "-"], text=True)
    pages = [p for p in text.split("\f") if p.strip()]
    assert len(pages) == 8
    for page, needle in zip(pages, ("coding agent", "Contributor IDs", "3,052", "72 wrong",
                                   "1,536", "8,322", "6/9", "a60b9d3")):
        assert needle in page
