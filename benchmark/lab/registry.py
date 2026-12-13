"""Explicit stage registry. Commands map to fixed modules, never to plan contents."""

from .stage import StageSpec
from .summary import STAGES

LAB_DOCS = "docs/research/kiro-evidence-lab"
SHARED = ("benchmark/lab/canonical.py", "benchmark/lab/summary.py", "benchmark/lab/runroot.py",
          "benchmark/lab/stage.py", "%s/summary.schema.json" % LAB_DOCS)


def _next(slug):
    return 'python3 -m benchmark.lab %s --run-root "$LAB_RUN"' % slug if slug else None


SPECS = {
    "bootstrap": StageSpec(
        stage="00-bootstrap", command="bootstrap",
        measured=SHARED + ("benchmark/lab/bootstrap.py", "benchmark/evidence", "tests/review",
                           "proxy/kiro_mcp_proxy.py", "%s/paper/paper.json" % LAB_DOCS,
                           "%s/paper/evidence.pdf" % LAB_DOCS, "%s/PROTOCOL.md" % LAB_DOCS,
                           "%s/SHIFT.md" % LAB_DOCS),
        plan="%s/plans/00-bootstrap.md" % LAB_DOCS, next_command=_next("oracle"),
        tests=("tests/test_lab_bootstrap.py",),
    ),
}


def implementation(command):
    """Return the execute function for a registered command. Fixed imports only."""
    if command == "bootstrap":
        from . import bootstrap
        return bootstrap.execute
    raise KeyError(command)


def dependencies():
    implemented = {spec.stage: list(spec.requires) for spec in SPECS.values()}
    return {"implemented": implemented, "planned_order": list(STAGES)}
