"""Safety-only hold: mutual exclusion does not establish Mathematics priority.

There is deliberately no release flag or expiry. Fixture mode is for disposable
local tests; this module supplies no real restart/admission protocol.
"""
import contextlib
import fcntl
import os
from pathlib import Path
import stat

from .common import read


HOLD_REASON = "restart_safety_mathematics_priority_unverified"


def config_hold(config):
    """Apply the hold to the exact configuration a caller will use."""
    if not isinstance(config, dict) or config.get("mode") != "fixture":
        return {"status": "paused", "reason": HOLD_REASON}
    return None


# Keep only observations and emergency holds. No calendar, release string,
# or configuration field may grant operational command authority.
PASSIVE_COMMANDS = frozenset({"status", "review-status", "pause", "stop", "review-hold"})
FIXTURE_INPUTS = frozenset({"review-import", "submit"})


def admission_hold(root):
    """Return before any workflow lock, discovery, review or ledger mutation."""
    try:
        config = read(Path(root) / "config.json")
    except (OSError, ValueError):
        config = None
    return config_hold(config)


@contextlib.contextmanager
def existing_peer_lock(path, expected):
    """Verify a pinned existing lock; never create a peer file or follow links.

    This is an exclusion primitive only. It does not promise priority or bounded
    release, and is not a way to lift admission_hold for real work.
    """
    path = Path(path)
    fields = ("device", "inode", "uid")
    if (not isinstance(expected, dict) or set(expected) != set(fields)
            or any(type(expected[k]) is not int or expected[k] < 0 for k in fields)
            or expected["uid"] != os.geteuid()):
        raise ValueError("peer lock identity unverified")
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("peer lock path is not canonical")
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    locked = False
    try:
        def validate():
            found, named = os.fstat(fd), path.lstat()
            identity = {"device": found.st_dev, "inode": found.st_ino, "uid": found.st_uid}
            if (not stat.S_ISREG(found.st_mode) or found.st_nlink != 1
                    or found.st_mode & 0o600 != 0o600 or identity != expected
                    or (named.st_dev, named.st_ino) != (found.st_dev, found.st_ino)
                    or not stat.S_ISREG(named.st_mode) or path.resolve(strict=True) != path):
                raise ValueError("peer lock identity changed or unreadable")
        validate()
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
            return
        locked = True
        validate()
        yield fd
    finally:
        if locked:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
