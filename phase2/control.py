#!/usr/bin/env python3
"""Operator CLI. Real work defaults paused; no date-based release."""
import argparse
import json
import os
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
    # A redirect can otherwise re-enter a pre-HOLD executable, even for
    # rollback. Do not trust a mutable config or a fixture flag for authority.
    # Keep status and emergency stop controls, never an activating operation.
    # Retain non-executing submission/response contract tests on disposable
    # fixtures only. Neither command is an authority to start or schedule work.
    fixture_input = args.command in restart_safety.FIXTURE_INPUTS
    if args.command not in restart_safety.PASSIVE_COMMANDS and (
            not fixture_input or restart_safety.admission_hold(args.root)):
        print(json.dumps({"status": "paused", "reason": restart_safety.HOLD_REASON}))
        raise SystemExit(2)
    root = args.root.resolve()
    if Path(__file__).resolve() != root / "snapshot/control.py":
        config = runner.verify_snapshot(root)
        if fixture_input and restart_safety.config_hold(config):
            parser.error("fixture identity changed")
        tail = [args.command]
        if args.command == "review-import":
            tail += ["--packet-id", args.packet_id, "--response", str(args.response.absolute())]
        if args.command == "submit":
            tail += ["--assignment", str(args.assignment.resolve())]
        if args.command == "review-hold":
            tail += ["--reason", args.reason]
        os.execv(config["python"], [config["python"], "-B", str(root / "snapshot/control.py"),
                                   "--root", str(root)] + tail)
    config = json.loads((root / "config.json").read_text())
    if fixture_input and restart_safety.config_hold(config):
        parser.error("fixture identity changed")
    if config.get("successor"):
        from pdac import standing
        result = standing.command(root, args)
    elif args.command == "status": result = runner.status(root)
    elif args.command in ("pause", "stop"):
        runner.pause(root)
        result = {"status": "pause_requested", "note": "active job stops at the next monitor poll; check status"}
    else:
        parser.error("this command requires a standing successor runtime")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    raise SystemExit(main())
