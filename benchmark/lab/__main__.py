"""Command-line entry point: python3 -m benchmark.lab <command> --run-root PATH."""

import argparse
import sys

from . import registry
from .canonical import EvidenceError
from .runroot import open_run
from .stage import run_stage, verify_stage
from .summary import STAGES


def build_parser():
    parser = argparse.ArgumentParser(prog="python3 -m benchmark.lab", description="Kiro evidence lab stages")
    commands = parser.add_subparsers(dest="command", required=True)

    bootstrap = commands.add_parser("bootstrap", help="Stage 00: replay the paper and refuse unverifiable evidence")
    bootstrap.add_argument("--run-root", required=True, help="private root .kiro-validation/lab/<run-id>")
    bootstrap.add_argument("--acp-test", help="sibling ACP_test checkout (default ../ACP_test)")
    bootstrap.add_argument("--paper-replay", help="optional private root of a completed REPRODUCE.md run")
    for name in ("surface", "model", "effort", "thinking"):
        bootstrap.add_argument("--%s" % name, help="operator-declared client %s, recorded as documented" % name)
    bootstrap.add_argument("--client-source", help="where the declared client values were observed")

    for command, spec in registry.SPECS.items():
        if command != "bootstrap":
            sub = commands.add_parser(command, help="Stage %s" % spec.stage)
            sub.add_argument("--run-root", required=True, help="private root .kiro-validation/lab/<run-id>")
            if command == "pilot":
                sub.add_argument("--live", action="store_true", help="operator-only live pilot; refuses without "
                                 "every prerequisite")
                sub.add_argument("--plan", help="committed machine-readable pilot plan (live only)")
                sub.add_argument("--approval", help="operator approval record bound to the plan digest (live only)")
                sub.add_argument("--budget-credits", help="positive finite credit ceiling (live only)")

    verify = commands.add_parser("verify", help="verify completed bundles against trusted records")
    verify.add_argument("--run-root", required=True)
    verify.add_argument("--stage", choices=STAGES, action="append", help="limit to one or more stages")
    verify.add_argument("--recorded", action="store_true", help="check measured files at each recorded revision "
                        "instead of the current tree (the Stage 14 view)")
    return parser


def _verify(args):
    try:
        run = open_run(args.run_root)
    except (OSError, EvidenceError) as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 2
    stages = args.stage or [s for s in STAGES if (run.records / ("%s.complete.json" % s)).exists()]
    if not stages:
        print("REFUSED: no completed stages in this run", file=sys.stderr)
        return 1
    code = 0
    if args.recorded:
        from .analysis import reconcile_stage
        records = {}
        for stage in stages:
            row, errors, _, record = reconcile_stage(run, stage, records)
            if record is not None:
                records[stage] = record
            print("%s: %s %s at %s" % ("VERIFIED" if not errors else "REFUSED", stage, row.get("status"),
                                       (row.get("revision") or "unknown")[:12]))
            for message in errors:
                print("  %s" % message)
            code = code or (1 if errors else 0)
        return code
    for stage in stages:
        result = verify_stage(run, stage)
        if result.ok:
            print("VERIFIED: %s %s attempt %d" % (stage, result.summary["status"], result.record["attempt"]))
        else:
            code = 1
            print("REFUSED: %s" % stage)
            for message in result.errors:
                print("  %s" % message)
    return code


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == "verify":
        return _verify(args)
    if args.command == "pilot" and any(getattr(args, k) for k in ("live", "plan", "approval", "budget_credits")):
        from . import pilot
        return pilot.live_main(args)
    spec = registry.SPECS[args.command]
    execute = registry.implementation(args.command)
    options = {key: value for key, value in vars(args).items() if key not in ("command", "run_root")}
    options["dependencies"] = registry.dependencies()
    return run_stage(spec, execute, run_root=args.run_root, options=options)


if __name__ == "__main__":
    sys.exit(main())
