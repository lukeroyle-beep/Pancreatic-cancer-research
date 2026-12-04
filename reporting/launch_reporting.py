#!/usr/bin/env python3
"""Attach bounded read-only reporting to the existing PDAC timer, with no new timer.

The launch entry point execs the exact original research command. A detached
waiter observes pipe EOF after that command exits and then runs reporting only.
No research command is ever run as a subprocess by this module.

IMPORTANT: the wrapped LaunchAgent intentionally differs from frozen worker
ownership checks. Run `restore` at quiescence before using frozen worker install,
uninstall, migration or rollback controls. The original plist is retained byte
for byte. Install/restore never kickstart or manually dispatch research.
"""
from __future__ import annotations
import argparse
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import select
import signal
import stat
import subprocess
import sys
import time

LABEL = "uk.lukeroyle.pdac.standing.v1"
FILES = ("export_worker_status.py", "upload_worker_status.py", "site_credentials.py", "run_site_reporting.py", "launch_reporting.py")
THREADS = {name: "1" for name in ("BLIS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")}
MANIFEST_KEYS = {"schema_version", "kind", "label", "runtime_root", "source_revision", "report_source_revision", "config_sha256", "python_sha256", "original_program_arguments", "original_plist_sha256", "original_plist_backup", "launcher_path", "launcher_sha256", "reporter_path", "reporter_sha256", "code_sha256", "reporting_state_dir", "reporter_timeout_seconds", "completion_wait_seconds"}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def plain_path(value):
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError("invalid local path")
    p = Path(value)
    if not p.is_absolute() or p.absolute() != p.resolve():
        raise ValueError("local paths must be absolute and cannot traverse symlinks")
    return p


def regular(path):
    p = plain_path(str(path))
    if not stat.S_ISREG(p.lstat().st_mode):
        raise ValueError("regular file required")
    return p


def atomic_bytes(path, value, mode=0o600):
    path = Path(path)
    temp = path.with_name(path.name + ".new-" + str(os.getpid()))
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(value); stream.flush(); os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists(): temp.unlink()


def canonical(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def read_manifest(path, expected_sha):
    path = regular(path)
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha or "") or digest(path) != expected_sha:
        raise ValueError("reporting manifest identity mismatch")
    raw = path.read_bytes()
    if len(raw) > 32768: raise ValueError("reporting manifest too large")
    def unique(pairs):
        d = {}
        for k, v in pairs:
            if k in d: raise ValueError("duplicate manifest field")
            d[k] = v
        return d
    m = json.loads(raw, object_pairs_hook=unique)
    if set(m) != MANIFEST_KEYS or m["schema_version"] != 1 or m["kind"] != "pdac_same_label_reporting_hook" or m["label"] != LABEL:
        raise ValueError("unrecognized reporting manifest")
    for key in ("source_revision", "report_source_revision"):
        if not isinstance(m[key], str) or not re.fullmatch(r"[a-f0-9]{40}", m[key]): raise ValueError("invalid revision")
    for key in ("config_sha256", "python_sha256", "original_plist_sha256", "launcher_sha256", "reporter_sha256"):
        if not isinstance(m[key], str) or not re.fullmatch(r"[a-f0-9]{64}", m[key]): raise ValueError("invalid digest")
    for key in ("runtime_root", "original_plist_backup", "launcher_path", "reporter_path", "reporting_state_dir"):
        plain_path(m[key])
    if m["reporter_timeout_seconds"] != 120 or m["completion_wait_seconds"] != 1200:
        raise ValueError("unapproved reporting time limit")
    code = m["code_sha256"]
    if not isinstance(code, dict) or set(code) != set(FILES) or any(not isinstance(v, str) or not re.fullmatch(r"[a-f0-9]{64}", v) for v in code.values()):
        raise ValueError("unapproved reporting code inventory")
    folder = Path(m["launcher_path"]).parent
    if Path(m["launcher_path"]).name != "launch_reporting.py" or Path(m["reporter_path"]) != folder / "run_site_reporting.py" or Path(m["original_plist_backup"]) != folder / "original-launchagent.plist":
        raise ValueError("reporting files must be co-located")
    if path != Path(m["reporting_state_dir"]) / "manifest.json": raise ValueError("manifest location mismatch")
    if m["launcher_sha256"] != code["launch_reporting.py"] or m["reporter_sha256"] != code["run_site_reporting.py"]:
        raise ValueError("reporting entrypoint digest mismatch")
    root = Path(m["runtime_root"])
    if root.name != "pdac-standing-v8": raise ValueError("this hook supports the reviewed v8 runtime only")
    for p in (folder, Path(m["reporting_state_dir"])):
        if p == root or root in p.parents or "Documents" in p.parts:
            raise ValueError("reporting installation and state must be outside research runtime and Documents")
    args = m["original_program_arguments"]
    if not isinstance(args, list) or len(args) != 6 or any(not isinstance(a, str) for a in args): raise ValueError("unapproved original command")
    if not Path(args[0]).is_absolute() or "\x00" in args[0] or ".." in Path(args[0]).parts:
        raise ValueError("invalid approved interpreter path")
    if args[1:] != ["-B", str(root / "snapshot/control.py"), "--root", str(root), "scheduled-cycle"]:
        raise ValueError("unapproved original command")
    return m


def original_identity(m, *, entrypoint=None):
    root = Path(m["runtime_root"])
    config_path = regular(root / "config.json")
    if digest(config_path) != m["config_sha256"]: raise ValueError("frozen configuration changed")
    cfg = json.loads(config_path.read_bytes())
    if cfg["source_revision"] != m["source_revision"] or cfg.get("launch_protocol") != "python-entry-v1" or cfg["python"] != m["original_program_arguments"][0] or cfg["python_sha256"] != m["python_sha256"]:
        raise ValueError("frozen execution identity changed")
    # The approved interpreter can itself be a versioned-environment symlink.
    if digest(cfg["python"]) != m["python_sha256"]: raise ValueError("interpreter identity changed")
    expected = cfg["snapshot_sha256"]
    actual = {str(p.relative_to(root / "snapshot")): digest(p) for p in (root / "snapshot").rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    if actual != expected: raise ValueError("frozen source identity changed")
    launcher = regular(m["launcher_path"])
    if entrypoint is not None and Path(entrypoint).resolve() != launcher: raise ValueError("launcher identity mismatch")
    if digest(launcher) != m["launcher_sha256"]: raise ValueError("launcher bytes changed")
    return cfg


def reporter_identity(m):
    folder = Path(m["launcher_path"]).parent
    for name, expected in m["code_sha256"].items():
        if digest(regular(folder / name)) != expected: raise ValueError("reporter bytes changed")


def wrapped_arguments(m, manifest_path, manifest_sha):
    return [m["original_program_arguments"][0], "-B", m["launcher_path"], "launch", "--manifest", str(manifest_path), "--manifest-sha256", manifest_sha]


def reporting_arguments(m):
    return [m["original_program_arguments"][0], "-B", m["reporter_path"], "--root", m["runtime_root"], "--state-dir", m["reporting_state_dir"], "--trigger", "scheduled-cycle", "--source-revision", m["report_source_revision"]]


def hook_receipt(m, status):
    # Fixed enum-only local diagnostics, never exceptions, command lines or output.
    try:
        atomic_bytes(Path(m["reporting_state_dir"]) / "launcher-status.json", canonical({"schema_version": 1, "observed_utc": datetime.now(timezone.utc).isoformat(), "status": status}))
    except OSError:
        pass


def launch(manifest_path, manifest_sha, *, exec_fn=os.execv, spawn_fn=subprocess.Popen, entrypoint=None):
    m = read_manifest(manifest_path, manifest_sha)
    original_identity(m, entrypoint=entrypoint or __file__)
    reader = writer = None
    try:
        reporter_identity(m)
        reader, writer = os.pipe()
        os.set_inheritable(writer, True)
        watcher = [m["original_program_arguments"][0], "-B", m["launcher_path"], "watch", "--manifest", str(manifest_path), "--manifest-sha256", manifest_sha, "--completion-fd", str(reader)]
        spawn_fn(watcher, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, pass_fds=(reader,), start_new_session=True)
    except (OSError, ValueError, subprocess.SubprocessError):
        hook_receipt(m, "reporter_start_failed_research_preserved")
        if writer is not None: os.close(writer); writer = None
    finally:
        if reader is not None: os.close(reader)
    try:
        # Preserve PID, parent=launchd, inherited thread limits and XPC identity.
        exec_fn(m["original_program_arguments"][0], m["original_program_arguments"])
    finally:
        # Real success replaces the process. This handles exec failure/test doubles.
        if writer is not None: os.close(writer)


def wait_for_eof(fd, timeout, *, monotonic=time.monotonic):
    deadline = monotonic() + timeout
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0: return False
        ready, _, _ = select.select([fd], [], [], remaining)
        if not ready: return False
        if os.read(fd, 1024) == b"": return True


def watch(manifest_path, manifest_sha, fd, *, popen=subprocess.Popen, wait_eof=wait_for_eof, entrypoint=None):
    m = read_manifest(manifest_path, manifest_sha)
    try:
        original_identity(m, entrypoint=entrypoint or __file__)
        if not stat.S_ISFIFO(os.fstat(fd).st_mode): raise ValueError("completion descriptor is not a pipe")
        completed = wait_eof(fd, m["completion_wait_seconds"])
    finally:
        os.close(fd)
    if not completed:
        hook_receipt(m, "completion_wait_timed_out"); return 0
    try:
        # Research may have exited through a health deferral; report that fact too.
        original_identity(m, entrypoint=entrypoint or __file__)
        reporter_identity(m)
        proc = popen(reporting_arguments(m), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True)
        try:
            code = proc.wait(timeout=m["reporter_timeout_seconds"])
        except subprocess.TimeoutExpired:
            # This process group belongs only to the reporting subprocess.
            try: os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError: pass
            proc.wait(timeout=5)
            hook_receipt(m, "reporting_timed_out"); return 0
        hook_receipt(m, "reporting_completed" if code == 0 else "reporting_failed")
    except (OSError, ValueError, subprocess.SubprocessError):
        hook_receipt(m, "reporting_failed")
    return 0


def run_launchctl(*args):
    return subprocess.run(["launchctl", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)


def registration(run=run_launchctl):
    result = run("print", f"gui/{os.getuid()}/{LABEL}")
    if result.returncode != 0: raise ValueError("standing registration unavailable")
    block = re.search(r"(?m)^\s*arguments = \{\s*\n(.*?)^\s*\}", result.stdout, re.DOTALL)
    active = re.search(r"\bactive count = (\d+)", result.stdout)
    if block is None or active is None: raise ValueError("standing registration cannot be verified")
    return {"arguments": [line.strip() for line in block[1].splitlines()], "active_count": int(active[1])}


@contextmanager
def existing_lock(path):
    p = regular(path)
    fd = os.open(p, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def quiescent(expected, run):
    current = registration(run)
    if current["arguments"] != expected: raise ValueError("standing launcher ownership mismatch")
    if current["active_count"] != 0: raise ValueError("standing worker must be quiescent")


def plist_constraints(data, original_args):
    p = plistlib.loads(data)
    if p.get("Label") != LABEL or p.get("ProgramArguments") != original_args or "Program" in p or p.get("StartInterval") != 900 or p.get("RunAtLoad") is not False or "KeepAlive" in p:
        raise ValueError("unapproved standing schedule")
    if p.get("EnvironmentVariables") != THREADS or p.get("ProcessType") != "Background" or p.get("Nice") != 10:
        raise ValueError("standing limits differ from reviewed configuration")
    return p


def replace_registration(plist_path, before, after, before_args, after_args, run):
    quiescent(before_args, run)
    if plist_path.read_bytes() != before: raise ValueError("standing plist changed")
    target = f"gui/{os.getuid()}/{LABEL}"
    if run("bootout", target).returncode != 0: raise RuntimeError("standing bootout failed; plist retained")
    try:
        atomic_bytes(plist_path, after, stat.S_IMODE(plist_path.stat().st_mode))
        if run("bootstrap", f"gui/{os.getuid()}", str(plist_path)).returncode != 0: raise RuntimeError("standing bootstrap failed")
        quiescent(after_args, run)
    except Exception as error:
        # One bounded restoration; no kickstart, retries or research dispatch.
        try:
            run("bootout", target)
            atomic_bytes(plist_path, before, stat.S_IMODE(plist_path.stat().st_mode))
            if run("bootstrap", f"gui/{os.getuid()}", str(plist_path)).returncode != 0: raise RuntimeError("restoration bootstrap failed")
            quiescent(before_args, run)
        except Exception:
            raise RuntimeError("launcher transition failed; restoration unverified") from None
        raise RuntimeError("launcher transition failed; previous registration restored") from None


def install(root, installation_dir, state_dir, report_source_revision, *, plist_path=None, source_dir=None, run=run_launchctl):
    root, folder, state = [plain_path(str(p)) for p in (root, installation_dir, state_dir)]
    if root.name != "pdac-standing-v8" or folder.exists() or (state.exists() and any(state.iterdir())):
        raise ValueError("require reviewed v8 and unused reporting directories")
    for p in (folder, state):
        if p == root or root in p.parents or "Documents" in p.parts: raise ValueError("reporting paths must be outside Documents and runtime")
    if not re.fullmatch(r"[a-f0-9]{40}", report_source_revision or ""): raise ValueError("exact report source revision required")
    config_path = regular(root / "config.json"); cfg = json.loads(config_path.read_bytes())
    args = [cfg["python"], "-B", str(root / "snapshot/control.py"), "--root", str(root), "scheduled-cycle"]
    plist_path = regular(plist_path or (Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")))
    source_dir = Path(source_dir or Path(__file__).parent).resolve()
    with existing_lock(plist_path.with_suffix(".lock")), existing_lock(root / "cycle.lock"):
        original = plist_path.read_bytes(); plist = plist_constraints(original, args); quiescent(args, run)
        folder.mkdir(parents=True, mode=0o700); folder.chmod(0o700)
        state.mkdir(parents=True, exist_ok=True, mode=0o700); state.chmod(0o700)
        for name in FILES:
            body = regular(source_dir / name).read_bytes()
            atomic_bytes(folder / name, body, 0o700)
        backup = folder / "original-launchagent.plist"; atomic_bytes(backup, original)
        code = {name: digest(folder / name) for name in FILES}
        m = {"schema_version": 1, "kind": "pdac_same_label_reporting_hook", "label": LABEL,
             "runtime_root": str(root), "source_revision": cfg["source_revision"], "report_source_revision": report_source_revision,
             "config_sha256": digest(config_path), "python_sha256": cfg["python_sha256"], "original_program_arguments": args,
             "original_plist_sha256": hashlib.sha256(original).hexdigest(), "original_plist_backup": str(backup),
             "launcher_path": str(folder / "launch_reporting.py"), "launcher_sha256": code["launch_reporting.py"],
             "reporter_path": str(folder / "run_site_reporting.py"), "reporter_sha256": code["run_site_reporting.py"], "code_sha256": code,
             "reporting_state_dir": str(state), "reporter_timeout_seconds": 120, "completion_wait_seconds": 1200}
        manifest = state / "manifest.json"; atomic_bytes(manifest, canonical(m)); manifest_sha = digest(manifest)
        checked = read_manifest(manifest, manifest_sha); original_identity(checked); reporter_identity(checked)
        wrapped = wrapped_arguments(m, manifest, manifest_sha)
        updated = dict(plist); updated["ProgramArguments"] = wrapped
        replacement = plistlib.dumps(updated, sort_keys=True)
        # This equality is the defining promise: no cadence, limits or environment edits.
        if {k:v for k,v in plistlib.loads(replacement).items() if k != "ProgramArguments"} != {k:v for k,v in plist.items() if k != "ProgramArguments"}:
            raise ValueError("schedule preservation failed")
        replace_registration(plist_path, original, replacement, args, wrapped, run)
        hook_receipt(m, "installed_waiting_for_natural_timer")
        return {"status": "installed_waiting_for_natural_timer", "manifest": str(manifest), "manifest_sha256": manifest_sha,
                "same_label": True, "interval_seconds": 900, "run_at_load": False, "manual_research_dispatch": False,
                "lifecycle_warning": "Restore the original launcher before frozen worker install, uninstall, migration or rollback controls."}


def restore(manifest_path, manifest_sha, *, plist_path=None, run=run_launchctl):
    m = read_manifest(manifest_path, manifest_sha); original_identity(m)
    plist_path = regular(plist_path or (Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")))
    original = regular(m["original_plist_backup"]).read_bytes()
    if hashlib.sha256(original).hexdigest() != m["original_plist_sha256"]: raise ValueError("original plist backup changed")
    plist_constraints(original, m["original_program_arguments"])
    with existing_lock(plist_path.with_suffix(".lock")), existing_lock(Path(m["runtime_root"]) / "cycle.lock"):
        current = plist_path.read_bytes()
        if current == original:
            quiescent(m["original_program_arguments"], run)
            return {"status": "already_direct", "exact_original_plist_restored": True}
        wrapped = wrapped_arguments(m, manifest_path, manifest_sha)
        expected = plistlib.loads(original); expected["ProgramArguments"] = wrapped
        if plistlib.loads(current) != expected: raise ValueError("wrapped plist ownership changed")
        replace_registration(plist_path, current, original, wrapped, m["original_program_arguments"], run)
        if plist_path.read_bytes() != original: raise ValueError("exact original plist restoration failed")
        hook_receipt(m, "restored_original_launcher")
        return {"status": "restored_original_launcher", "exact_original_plist_restored": True, "manual_research_dispatch": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("launch", "watch", "restore"):
        p = sub.add_parser(name); p.add_argument("--manifest", type=Path, required=True); p.add_argument("--manifest-sha256", required=True)
        if name == "watch": p.add_argument("--completion-fd", type=int, required=True)
    p = sub.add_parser("install")
    for name in ("root", "installation-dir", "state-dir"): p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--source-revision", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "launch": launch(args.manifest, args.manifest_sha256); return 0
        if args.command == "watch": return watch(args.manifest, args.manifest_sha256, args.completion_fd)
        if args.command == "restore": result = restore(args.manifest, args.manifest_sha256)
        else: result = install(args.root, args.installation_dir, args.state_dir, args.source_revision)
        print(json.dumps(result)); return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        # Launch failures cannot expose raw research output or exception paths.
        if args.command not in ("launch", "watch"):
            print(json.dumps({"status": "failed", "error_type": type(error).__name__, "reason": str(error) if isinstance(error, (ValueError, RuntimeError)) else "local_operation_failed"}))
        return 1


if __name__ == "__main__": raise SystemExit(main())
