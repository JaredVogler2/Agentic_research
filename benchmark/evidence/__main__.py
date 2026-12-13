"""Command-line entry point for staged evidence validation."""

import argparse
import sys

from .integrity import record_execution
from .preflight import run_preflight
from .replay import run_replay, write_replay
from .verify import run_verify, write_verify
from .views import run_views, write_views
from .metering import run_metering, write_metering
from .canary import run_canary
from .controller import run_controller
from .trial import run_trial
from .report import run_report
from .publication import publish_validation, publish_comparisons


def build_parser():
    parser = argparse.ArgumentParser(description="Evidence-preserving Kiro validation harness")
    subparsers = parser.add_subparsers(dest="command", required=True)

    preflight = subparsers.add_parser("preflight", help="validate and inventory frozen experiment inputs")
    preflight.add_argument("--fixtures", required=True, help="directory containing demo_jobs.json and expected_results.json")
    preflight.add_argument("--out", required=True, help="stage output directory")
    preflight.add_argument(
        "--research-sources",
        default=".kiro-validation/sources/Agentic_research",
        help="frozen Agentic_research source root",
    )
    preflight.add_argument("--repository-root", default=".", help="working Agentic_research root")

    replay = subparsers.add_parser("replay", help="reproduce the four offline paper findings")
    replay.add_argument("--fixtures", required=True, help="directory containing frozen fixture JSON files")
    replay.add_argument("--out", required=True, help="stage output directory")
    replay.add_argument(
        "--research-sources",
        default=".kiro-validation/sources/Agentic_research",
        help="frozen Agentic_research source root",
    )
    replay.add_argument(
        "--wrong-expectation",
        action="store_true",
        help=argparse.SUPPRESS,
    )

    verify = subparsers.add_parser("verify", help="grade candidate behavior with an independent SQLite oracle")
    verify.add_argument("--fixtures", required=True, help="directory containing frozen fixture JSON files")
    verify.add_argument("--out", required=True, help="stage output directory")
    verify.add_argument("--private-suite", help="optional evaluator-owned held-out suite JSON")

    views = subparsers.add_parser("views", help="exercise exact, bounded and expandable MCP views")
    views.add_argument("--fixtures", required=True, help="directory containing frozen fixture JSON files")
    views.add_argument("--out", required=True, help="stage output directory")
    views.add_argument("--repository-root", default=".", help="working Agentic_research root")

    metering = subparsers.add_parser("metering", help="measure clamp, bounding and recovery at task scope")
    metering.add_argument("--fixtures", required=True, help="directory containing frozen fixture JSON files")
    metering.add_argument("--out", required=True, help="stage output directory")
    metering.add_argument("--repository-root", default=".", help="working Agentic_research root")
    metering.add_argument(
        "--research-sources",
        default=".kiro-validation/sources/Agentic_research",
        help="frozen Agentic_research source root",
    )

    canary = subparsers.add_parser("canary", help="run direct MCP and scripted ACP canary scenarios")
    canary.add_argument("--fixtures", required=True, help="directory containing frozen fixture JSON files")
    canary.add_argument("--out", required=True, help="stage output root")
    canary.add_argument("--repository-root", default=".", help="working Agentic_research root")
    canary.add_argument("--live", action="store_true", help="request the separately gated live path")
    canary.add_argument("--budget-credits", type=float, help="positive finite operator-supplied checkpoint budget")
    canary.add_argument("--budget-mode", choices=["checkpoint", "hard"], help="budget enforcement semantics")

    controller = subparsers.add_parser("controller", help="replay stop, expand, review and handoff policies")
    controller.add_argument("--fixtures", required=True, help="directory containing frozen fixture JSON files")
    controller.add_argument("--out", required=True, help="stage output directory")
    controller.add_argument("--run-root", default=".kiro-validation/dev", help="root containing stages 01 through 05")

    trial = subparsers.add_parser("trial", help="run the frozen offline paired trial")
    trial.add_argument("--fixtures", required=True, help="directory containing frozen fixture JSON files")
    trial.add_argument("--out", required=True, help="fresh or compatible trial output directory")
    trial.add_argument("--live", action="store_true", help="request separately gated live pilot")
    trial.add_argument("--plan", help="frozen live pilot plan")
    trial.add_argument("--budget-credits", type=float, help="positive finite live budget")

    report = subparsers.add_parser("report", help="analyze frozen trial records without rerunning participants")
    report.add_argument("--fixtures", required=True, help="directory containing frozen fixture JSON files")
    report.add_argument("--trial-dir", required=True, help="stage 07 trial directory")
    report.add_argument("--out", required=True, help="stage report output directory")
    report.add_argument("--run-root", default=".kiro-validation/dev", help="root containing earlier stage evidence")

    publish = subparsers.add_parser("publish", help="publish a deterministic sanitized Stage 08 snapshot or a lab run")
    publish.add_argument("--report-dir", help="passing Stage 08 report directory (historical, required there)")
    publish.add_argument("--fixtures", help="frozen fixture directory used by Stage 08 (historical, required there)")
    publish.add_argument("--trial-dir", help="frozen Stage 07 trial directory (historical, required there)")
    publish.add_argument("--run-root", help="root containing Stages 01 through 06 (historical, required there)")
    publish.add_argument("--paper-out", help="also recompute and publish the synthetic paper experiments")
    publish.add_argument("--comparison-out", help="also evaluate and publish the self-authored offline comparisons")
    publish.add_argument("--lab-run-root", help="publish a reconciled Stage 14 lab run; needs an explicit --out")
    publish.add_argument("--out", help="tracked review-package directory (historical default "
                                       "docs/research/validation-results)")
    return parser


HISTORICAL_PUBLISH = ("report_dir", "fixtures", "trial_dir", "run_root")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "publish" and args.lab_run_root:
        if any(getattr(args, k) for k in HISTORICAL_PUBLISH + ("paper_out", "comparison_out")):
            parser.error("--lab-run-root cannot be combined with historical publication arguments")
        if not args.out:
            parser.error("--lab-run-root needs an explicit --out")
        from benchmark.lab.release import publish_lab
        return publish_lab(args.lab_run_root, args.out)
    if args.command == "publish":
        missing = ["--%s" % k.replace("_", "-") for k in HISTORICAL_PUBLISH if not getattr(args, k)]
        if missing:
            parser.error("the following arguments are required: %s" % ", ".join(missing))
        args.out = args.out or "docs/research/validation-results"
    if args.command == "preflight":
        manifest, path = run_preflight(
            fixtures=args.fixtures,
            out=args.out,
            research_sources=args.research_sources,
            repository_root=args.repository_root,
        )
        print("%s: %s" % (manifest["status"], path))
        for error in manifest["errors"]:
            print("ERROR: %s" % error, file=sys.stderr)
        if manifest["status"] == "PASS":
            record_execution("00-preflight", args.out)
        return 0 if manifest["status"] == "PASS" else 1
    if args.command == "replay":
        result = run_replay(
            fixtures=args.fixtures,
            research_sources=args.research_sources,
            wrong_expectation=args.wrong_expectation,
        )
        path = write_replay(result, args.out)
        print("%s: %s" % (result["status"], path))
        for error in result["errors"]:
            print("ERROR: %s" % error, file=sys.stderr)
        if result["status"] == "PASS":
            record_execution("01-replay", args.out)
        return 0 if result["status"] == "PASS" else 1
    if args.command == "verify":
        result = run_verify(fixtures=args.fixtures, private_suite=args.private_suite)
        path = write_verify(result, args.out)
        print("%s: %s" % (result["status"], path))
        for error in result["errors"]:
            print("ERROR: %s" % error, file=sys.stderr)
        if result["status"] == "PASS":
            record_execution("02-verify", args.out)
        return 0 if result["status"] == "PASS" else 1
    if args.command == "views":
        result = run_views(fixtures=args.fixtures, out=args.out, repository_root=args.repository_root)
        path = write_views(result, args.out)
        print("%s: %s" % (result["status"], path))
        for error in result["errors"]:
            print("ERROR: %s" % error, file=sys.stderr)
        if result["status"] == "PASS":
            record_execution("03-views", args.out)
        return 0 if result["status"] == "PASS" else 1
    if args.command == "metering":
        result = run_metering(
            fixtures=args.fixtures,
            out=args.out,
            repository_root=args.repository_root,
            research_sources=args.research_sources,
        )
        path = write_metering(result, args.out)
        print("%s: %s" % (result["status"], path))
        for error in result["errors"]:
            print("ERROR: %s" % error, file=sys.stderr)
        if result["status"] == "PASS":
            record_execution("04-metering", args.out)
        return 0 if result["status"] == "PASS" else 1
    if args.command == "canary":
        report, path = run_canary(
            fixtures=args.fixtures,
            out=args.out,
            repository_root=args.repository_root,
            live=args.live,
            budget_credits=args.budget_credits,
            budget_mode=args.budget_mode,
        )
        print("%s: %s" % (report["status"], path))
        for error in report["errors"]:
            print("ERROR: %s" % error, file=sys.stderr)
        if report["status"] == "PASS":
            record_execution("05-canary", args.out)
        return 0 if report["status"] == "PASS" else 1
    if args.command == "controller":
        result = run_controller(fixtures=args.fixtures, out=args.out, run_root=args.run_root)
        print("%s: %s/summary.json" % (result["status"], args.out.rstrip("/")))
        for error in result["errors"]:
            print("ERROR: %s" % error, file=sys.stderr)
        if result["status"] == "PASS":
            record_execution("06-controller", args.out)
        return 0 if result["status"] == "PASS" else 1
    if args.command == "trial":
        result = run_trial(
            fixtures=args.fixtures,
            out=args.out,
            live=args.live,
            plan=args.plan,
            budget_credits=args.budget_credits,
        )
        print("%s: %s/summary.json" % (result["status"], args.out.rstrip("/")))
        for error in result["errors"]:
            print("ERROR: %s" % error, file=sys.stderr)
        return 0 if result["status"] == "PASS" else 1
    if args.command == "report":
        result = run_report(
            fixtures=args.fixtures,
            trial_dir=args.trial_dir,
            out=args.out,
            run_root=args.run_root,
        )
        print("%s: %s/report.md" % (result["status"], args.out.rstrip("/")))
        for error in result["errors"]:
            print("ERROR: %s" % error, file=sys.stderr)
        return 0 if result["status"] == "PASS" else 1
    if args.command == "publish":
        report_path, summary_path = publish_validation(
            args.report_dir, args.out, args.fixtures, args.trial_dir, args.run_root
        )
        print("PASS: %s %s" % (report_path, summary_path))
        if args.paper_out:
            print("Paper record: %s" % publish_comparisons(args.paper_out, paper=True))
        if args.comparison_out:
            print("Comparison record: %s" % publish_comparisons(args.comparison_out))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
