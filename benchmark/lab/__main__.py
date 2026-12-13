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

    verify = commands.add_parser("verify", help="verify completed bundles against trusted records")
    verify.add_argument("--run-root", required=True)
    verify.add_argument("--stage", choices=STAGES, action="append", help="limit to one or more stages")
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
    spec = registry.SPECS[args.command]
    execute = registry.implementation(args.command)
    options = {key: value for key, value in vars(args).items() if key not in ("command", "run_root")}
    options["dependencies"] = registry.dependencies()
    return run_stage(spec, execute, run_root=args.run_root, options=options)


if __name__ == "__main__":
    sys.exit(main())
