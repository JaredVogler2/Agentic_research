import os

import pytest

from proxy.kiro_mcp_proxy import DEFAULT_POLICY, Proxy, append_private_jsonl

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX file modes and links")


def test_legacy_stats_private_directory(tmp_path):
    stats = tmp_path / "counts.jsonl"
    proxy = Proxy({"policy": dict(DEFAULT_POLICY), "upstreams": {}}, stats_file=stats)
    tmp_path.chmod(0o755)
    proxy.record("test", 1, 1, False)
    assert not stats.exists()
    tmp_path.chmod(0o700)
    proxy.record("test", 1, 1, False)
    assert stats.stat().st_mode & 0o777 == 0o600


def test_hardlink_rejected(tmp_path):
    existing = tmp_path / "other"
    existing.write_text("keep")
    path = tmp_path / "events"
    os.link(existing, path)
    with pytest.raises(OSError):
        append_private_jsonl(path, "{}")
    assert existing.read_text() == "keep"


def test_parent_replaced_after_inspection(tmp_path, monkeypatch):
    target = tmp_path / "target"
    target.mkdir(mode=0o700)
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    path = private / "events"
    real_open = os.open

    def swap_before_create(filename, flags, *args, **kwargs):
        if flags & os.O_CREAT:
            private.rename(tmp_path / "moved")
            private.symlink_to(target)
        return real_open(filename, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swap_before_create)
    append_private_jsonl(path, "{}")
    assert not (target / "events").exists()
    assert (tmp_path / "moved/events").read_text() == "{}\n"
