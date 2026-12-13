#!/usr/bin/env python3
"""Retired operator CLI. Only frozen, non-dispatch fixture inputs remain."""
import argparse
import json
from pathlib import Path

from pdac import runner, restart_safety


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--mode", choices=("fixture", "real"), default="real")
    init.add_argument("--predecessor", type=Path, help="New standing runtime; preserve prior ledger without seeding")
    sub.add_parser("status")
    sub.add_parser("dispatch")
    sub.add_parser("scheduled-cycle")
    sub.add_parser("discover")
    submit = sub.add_parser("submit")
    submit.add_argument("--assignment", required=True, type=Path)
    commissioning = sub.add_parser("commission")
    commissioning.add_argument("--disposition", required=True, type=Path)
    sub.add_parser("commission-stop")
    sub.add_parser("rollback")
    sub.add_parser("model-status")
    sub.add_parser("review-status")
    for name in ("review-commission", "review-commission-recovery", "review-activate", "review-upgrade-release"):
        action = sub.add_parser(name)
        action.add_argument("--authorization", required=True)
    review_hold = sub.add_parser("review-hold")
    review_hold.add_argument("--reason", required=True)
    review_import = sub.add_parser("review-import")
    review_import.add_argument("--packet-id", required=True)
    review_import.add_argument("--response", required=True, type=Path)
    sub.add_parser("pause")
    sub.add_parser("stop")
    resume = sub.add_parser("resume")
    resume.add_argument("--release-pause", help="Record Luke's explicit authorization; never infer from date")
    sub.add_parser("install-launchd")
    sub.add_parser("uninstall")
    args = parser.parse_args()
    # Never redirect into an old snapshot, even for status (which may write)
    # or a stop request. Refusal is not confirmation that a service stopped.
    if (args.command not in restart_safety.FIXTURE_COMMANDS
            or Path(__file__).resolve() != args.root.resolve() / "snapshot/control.py"
            or restart_safety.admission_hold(args.root)):
        print(json.dumps({"status": "refused", "reason": restart_safety.HOLD_REASON,
                          "live_status": "unknown"}))
        raise SystemExit(2)
    root = args.root.resolve()
    config = runner.verify_snapshot(root)
    if restart_safety.config_hold(config):
        parser.error("fixture identity changed")
    if config.get("successor"):
        from pdac import standing
        result = standing.command(root, args)
    elif args.command == "status":
        result = runner.status(root)
    else:
        parser.error("this command requires a standing successor fixture")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
