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
    sub.add_parser("status")
    sub.add_parser("dispatch")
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
        os.execv(config["python"], [config["python"], "-B", str(root / "snapshot/control.py"),
                                   "--root", str(root)] + tail)
    if args.command == "init":
        result = runner.initialize(root, Path(__file__).resolve().parent, args.mode)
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
    else:
        runner.uninstall_launchd(root)
        result = {"status": "launchd_removed_runtime_retained"}
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
