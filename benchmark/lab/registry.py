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
    "oracle": StageSpec(
        stage="01-oracle", command="oracle",
        measured=SHARED + ("benchmark/lab/oracle.py", "benchmark/lab/families.py", "benchmark/lab/candidates.py",
                           "benchmark/evidence/view_audit.py"),
        plan="%s/plans/01-oracle.md" % LAB_DOCS, requires=("00-bootstrap",), next_command=_next("synthesis"),
        tests=("tests/test_lab_oracle.py",),
    ),
    "synthesis": StageSpec(
        stage="02-synthesis", command="synthesis",
        measured=SHARED + ("benchmark/lab/synthesis.py", "benchmark/lab/mcp.py", "benchmark/lab/oracle.py",
                           "benchmark/lab/families.py", "benchmark/lab/candidates.py", "benchmark/evidence/view_audit.py",
                           "proxy/kiro_mcp_proxy.py", "%s/paper/paper.json" % LAB_DOCS),
        plan="%s/plans/02-synthesis.md" % LAB_DOCS, requires=("00-bootstrap", "01-oracle"),
        next_command=_next("expansion"), tests=("tests/test_lab_synthesis.py",),
    ),
    "expansion": StageSpec(
        stage="03-expansion", command="expansion",
        measured=SHARED + ("benchmark/lab/expansion.py", "benchmark/lab/mcp.py", "benchmark/lab/synthesis.py",
                           "benchmark/lab/oracle.py", "benchmark/lab/families.py", "benchmark/evidence/view_audit.py",
                           "proxy/kiro_mcp_proxy.py"),
        plan="%s/plans/03-expansion.md" % LAB_DOCS, requires=("00-bootstrap", "01-oracle", "02-synthesis"),
        next_command=_next("freshness"), tests=("tests/test_lab_expansion.py",),
    ),
    "freshness": StageSpec(
        stage="04-freshness", command="freshness",
        measured=SHARED + ("benchmark/lab/freshness.py", "benchmark/lab/oracle.py", "benchmark/lab/families.py",
                           "benchmark/evidence/membership.py", "benchmark/evidence/adaptive.py",
                           "benchmark/evidence/view_audit.py", "%s/plans/04-freshness-addendum.md" % LAB_DOCS),
        plan="%s/plans/04-freshness.md" % LAB_DOCS, requires=("00-bootstrap", "01-oracle", "03-expansion"),
        next_command=_next("acp"), tests=("tests/test_lab_freshness.py",),
    ),
    "acp": StageSpec(
        stage="05-acp", command="acp",
        measured=SHARED + ("benchmark/lab/acp.py", "benchmark/lab/acp_demo.py", "benchmark/lab/scripted_agent.py",
                           "benchmark/lab/mcp.py", "benchmark/lab/acp_catalog.example.json"),
        plan="%s/plans/05-acp.md" % LAB_DOCS, requires=("00-bootstrap", "01-oracle", "03-expansion", "04-freshness"),
        next_command=_next("claims"), tests=("tests/test_lab_acp.py",),
    ),
    "claims": StageSpec(
        stage="06-claims", command="claims",
        measured=SHARED + ("benchmark/lab/claims.py", "benchmark/lab/claim_hook.py", "benchmark/lab/claim_hook.example.json",
                           "benchmark/lab/acp.py", "benchmark/lab/acp_demo.py", "benchmark/lab/mcp.py",
                           "benchmark/lab/oracle.py"),
        plan="%s/plans/06-claims.md" % LAB_DOCS, requires=("00-bootstrap", "01-oracle", "03-expansion", "04-freshness",
                                                          "05-acp"),
        next_command=_next("compaction"), tests=("tests/test_lab_claims.py",),
    ),
    "compaction": StageSpec(
        stage="07-compaction", command="compaction",
        measured=SHARED + ("benchmark/lab/compaction.py", "benchmark/lab/compaction_hooks.py",
                           "benchmark/lab/compaction_hooks.example.json"),
        plan="%s/plans/07-compaction.md" % LAB_DOCS, requires=("04-freshness", "05-acp", "06-claims"),
        next_command=_next("routing"), tests=("tests/test_lab_compaction.py",),
    ),
    "routing": StageSpec(
        stage="08-routing", command="routing",
        measured=SHARED + ("benchmark/lab/routing.py", "benchmark/lab/claims.py", "benchmark/lab/acp.py",
                           "benchmark/lab/acp_demo.py", "benchmark/lab/mcp.py"),
        plan="%s/plans/08-routing.md" % LAB_DOCS, requires=("00-bootstrap", "05-acp", "06-claims", "07-compaction"),
        next_command=_next("delegation"), tests=("tests/test_lab_routing.py",),
    ),
    "delegation": StageSpec(
        stage="09-delegation", command="delegation", measured=SHARED + ("benchmark/lab/delegation.py",),
        plan="%s/plans/09-delegation.md" % LAB_DOCS, requires=("03-expansion", "04-freshness", "06-claims",
                                                              "08-routing"),
        next_command=_next("specs"), tests=("tests/test_lab_delegation.py",),
    ),
    "specs": StageSpec(
        stage="10-specs", command="specs",
        measured=SHARED + ("benchmark/lab/specs.py", "benchmark/lab/spec_fixture"),
        plan="%s/plans/10-specs.md" % LAB_DOCS, requires=("01-oracle", "06-claims", "09-delegation"),
        next_command=_next("context"), tests=("tests/test_lab_specs.py",),
    ),
    "context": StageSpec(
        stage="11-context", command="context", measured=SHARED + ("benchmark/lab/context.py",),
        plan="%s/plans/11-context.md" % LAB_DOCS, requires=("07-compaction", "08-routing", "10-specs"),
        next_command=_next("handoff"), tests=("tests/test_lab_context.py",),
    ),
    "handoff": StageSpec(
        stage="12-handoff", command="handoff",
        measured=SHARED + ("benchmark/lab/handoff.py", "benchmark/lab/specs.py", "benchmark/lab/spec_fixture"),
        plan="%s/plans/12-handoff.md" % LAB_DOCS, requires=("09-delegation", "10-specs", "11-context"),
        next_command=_next("pilot"), tests=("tests/test_lab_handoff.py",),
    ),
    "pilot": StageSpec(
        stage="13-pilot", command="pilot",
        measured=SHARED + ("benchmark/lab/pilot.py", "benchmark/lab/pilot_server.py", "benchmark/lab/pilot_agent.py",
                           "benchmark/lab/scripted_agent.py", "benchmark/lab/acp.py", "benchmark/lab/acp_demo.py",
                           "benchmark/lab/mcp.py", "benchmark/lab/claims.py", "benchmark/lab/oracle.py",
                           "benchmark/lab/families.py", "benchmark/lab/freshness.py", "benchmark/lab/handoff.py",
                           "benchmark/lab/specs.py", "benchmark/lab/spec_fixture", "benchmark/evidence/membership.py",
                           "benchmark/evidence/view_audit.py", "%s/plans/13-pilot-v2.json" % LAB_DOCS),
        plan="%s/plans/13-pilot-v2.md" % LAB_DOCS,
        requires=("00-bootstrap", "01-oracle", "02-synthesis", "03-expansion", "04-freshness", "05-acp", "06-claims",
                  "07-compaction", "08-routing", "09-delegation", "10-specs", "11-context", "12-handoff"),
        next_command=_next("analysis"), tests=("tests/test_lab_pilot.py",),
    ),
    "analysis": StageSpec(
        stage="14-analysis", command="analysis",
        measured=SHARED + ("benchmark/lab/analysis.py", "benchmark/lab/publish.py", "benchmark/lab/pilot.py",
                           "benchmark/lab/pilot_server.py", "benchmark/lab/pilot_agent.py", "benchmark/lab/claims.py",
                           "benchmark/lab/acp.py", "benchmark/lab/handoff.py", "benchmark/lab/specs.py",
                           "benchmark/lab/freshness.py", "benchmark/lab/oracle.py", "benchmark/lab/families.py",
                           "benchmark/lab/registry.py", "benchmark/evidence/__main__.py"),
        requires=(), next_command=None, tests=("tests/test_lab_analysis.py", "tests/test_evidence_paper.py"),
    ),
}


def implementation(command):
    """Return the execute function for a registered command. Fixed imports only."""
    if command == "bootstrap":
        from . import bootstrap
        return bootstrap.execute
    if command == "oracle":
        from . import oracle
        return oracle.execute
    if command == "synthesis":
        from . import synthesis
        return synthesis.execute
    if command == "expansion":
        from . import expansion
        return expansion.execute
    if command == "freshness":
        from . import freshness
        return freshness.execute
    if command == "acp":
        from . import acp
        return acp.execute
    if command == "claims":
        from . import claims
        return claims.execute
    if command == "compaction":
        from . import compaction
        return compaction.execute
    if command == "routing":
        from . import routing
        return routing.execute
    if command == "delegation":
        from . import delegation
        return delegation.execute
    if command == "specs":
        from . import specs
        return specs.execute
    if command == "context":
        from . import context
        return context.execute
    if command == "handoff":
        from . import handoff
        return handoff.execute
    if command == "pilot":
        from . import pilot
        return pilot.execute
    if command == "analysis":
        from . import analysis
        return analysis.execute
    raise KeyError(command)


def dependencies():
    implemented = {spec.stage: list(spec.requires) for spec in SPECS.values()}
    return {"implemented": implemented, "planned_order": list(STAGES)}


def mcp_handler(name):
    """Fixed MCP server handlers for `python3 -m benchmark.lab.mcp`. Never resolved from configuration code."""
    if name == "synthesis":
        from . import synthesis
        return synthesis.McpHandler
    if name == "expansion":
        from . import expansion
        return expansion.McpHandler
    if name == "acpdemo":
        from . import acp_demo
        return acp_demo.McpHandler
    if name == "pilot":
        from . import pilot_server
        return pilot_server.McpHandler
    raise KeyError(name)
