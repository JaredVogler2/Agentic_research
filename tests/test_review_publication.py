from pathlib import Path

from benchmark.evidence.publication import publish_comparisons


def test_comparison_replays_published_bytes(tmp_path):
    actual = publish_comparisons(tmp_path)
    published = Path(__file__).resolve().parents[1] / "docs/research/independent-review/comparison.json"
    assert actual.read_bytes() == published.read_bytes()
