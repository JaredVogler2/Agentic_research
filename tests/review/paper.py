"""Recompute the paper from fixed synthetic sources. No run paths or raw payloads."""

from hashlib import sha256
import json
from pathlib import Path

import adaptive
import import_transport
import limits
import transfer


def study():
    warehouse = limits.evaluate()
    root = Path(__file__).resolve().parents[2]
    sources = [*root.glob("tests/review/*.py"), *root.glob("benchmark/evidence/*.py"),
               root / "proxy/kiro_mcp_proxy.py", root / "docs/research/kiro-evidence-lab/PROTOCOL.md",
               root / "docs/research/kiro-evidence-lab/SHIFT.md"]
    return {
        "schema_version": 1,
        "evidence": "offline synthetic development experiments, no Kiro participant",
        "sha256": {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest() for p in sources},
        "warehouse": warehouse, "transfer": transfer.evaluate(warehouse["selected"]),
        "freshness": adaptive.evaluate(), "imports": import_transport.evaluate(),
    }


if __name__ == "__main__":
    print(json.dumps(study(), sort_keys=True, allow_nan=False))
