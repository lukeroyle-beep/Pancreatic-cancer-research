#!/usr/bin/env python3
"""Operator CLI. Real work defaults paused; no date-based release."""
import argparse
import json
import os
from pathlib import Path

from pdac import runner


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
    root = args.root.resolve()
    # All operational commands execute the recorded snapshot, even if called
    # through the editable checkout. init is the sole source-install operation.
    if args.command != "init" and Path(__file__).resolve() != root / "snapshot/control.py":
        config = runner.verify_snapshot(root)
        tail = [args.command]
        if args.command == "resume" and args.release_pause:
            tail += ["--release-pause", args.release_pause]
        if args.command == "commission":
            tail += ["--disposition", str(args.disposition.resolve())]
        if args.command == "review-import":
            tail += ["--packet-id", args.packet_id, "--response", str(args.response.absolute())]
        if args.command in ("review-commission", "review-commission-recovery", "review-activate", "review-upgrade-release"):
            tail += ["--authorization", args.authorization]
        if args.command == "review-hold":
            tail += ["--reason", args.reason]
        if args.command == "submit":
            tail += ["--assignment", str(args.assignment.resolve())]
        os.execv(config["python"], [config["python"], "-B", str(root / "snapshot/control.py"),
                                   "--root", str(root)] + tail)
    if args.command == "init":
        result = runner.initialize(root, Path(__file__).resolve().parent, args.mode, args.predecessor)
    elif json.loads((root / "config.json").read_text()).get("successor"):
        from pdac import standing
        result = standing.command(root, args)
    elif args.command == "status": result = runner.status(root)
    elif args.command == "dispatch": result = runner.dispatch(root)
    elif args.command in ("pause", "stop"):
        runner.pause(root)
        result = {"status": "pause_requested", "note": "active job stops at the next monitor poll; check status"}
    elif args.command == "resume":
        runner.resume(root, args.release_pause)
        result = {"status": "resumed"}
    elif args.command == "install-launchd":
        runner.install_launchd(root)
        result = {"status": "launchd_registered"}
    elif args.command == "uninstall":
        runner.uninstall_launchd(root)
        result = {"status": "launchd_removed_runtime_retained"}
    else:
        parser.error("this command requires a standing successor runtime")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
