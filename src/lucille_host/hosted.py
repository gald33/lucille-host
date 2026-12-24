"""Whether this host runs in a hosted sandbox (decisions/0006).

The host's promise is that it never runs a command line it was sent (decisions/0001). Inside a
sandbox that Lucille provides and throws away, that promise is relaxed for one operation,
``shell.run``. This module decides whether the host is in such a sandbox. It is the only place that
decides, and ``ops.Operation.available`` asks it, so the operation does not exist anywhere else: it
cannot be enabled in a policy, is refused ``not_enabled`` if requested, and is left out of
``host.describe``.

Hosted mode is on only when all of these hold, each read from the system at the moment of asking:

- the OS is Linux, and the host is not uid 0 (it refuses uid 0 anyway, decisions/0004);
- ``/etc/lucille-host/hosted`` is a regular file (not a link) owned by uid 0 that the group and
  everyone else cannot write, and the first line of its content is exactly :data:`MARKER_LINE`;
- every folder above it is owned by uid 0 and not writable by group or others;
- the host's own user cannot write the file or its folder (``os.access``, which also reflects ACLs
  and a read-only mount).

The host's own user can therefore neither create nor change the marker: only root can. Installing
it takes a deliberate root act (``hosted/Dockerfile`` does it, as a build step). The marker path is
a constant, not read from the environment, a setting or a command line: nothing the host's user
controls can point it elsewhere. A test replaces :func:`is_hosted` as a whole, never the path.

What this does not prove: that the host really is inside a disposable sandbox. A user who is root on
their own Linux computer can create the marker there. That user already owns the computer, and the
promise this relaxes is about what Lucille, not the user, can make the host run; decisions/0006
says so in its threat model.
"""

from __future__ import annotations

import os
import stat
import sys
from collections.abc import Callable
from typing import Final

__all__ = ["MARKER", "MARKER_LINE", "is_hosted", "judge"]

# Where the marker is, and its first line.
MARKER: Final = "/etc/lucille-host/hosted"
MARKER_LINE: Final = b"lucille-host-hosted/1"
_READ_MAX: Final = 256


def _locked(info: os.stat_result, *, directory: bool) -> bool:
    kind = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    return kind and info.st_uid == 0 and info.st_mode & (stat.S_IWGRP | stat.S_IWOTH) == 0


def judge(
    *,
    platform: str,
    euid: int,
    marker: os.stat_result | None,
    parents: list[os.stat_result | None],
    content: bytes | None,
    writable: bool,
) -> bool:
    """The rule, over what was read. ``parents`` are the folders above the marker, each as
    ``lstat`` gave it or None where it could not be read; ``writable`` is whether the host's own
    user can write the marker or its folder."""
    if not platform.startswith("linux") or euid == 0:
        return False
    if marker is None or not _locked(marker, directory=False):
        return False
    if not parents or any(info is None or not _locked(info, directory=True) for info in parents):
        return False
    if writable or content is None:
        return False
    first = content.split(b"\n", 1)[0]
    return first == MARKER_LINE


def _lstat(path: str) -> os.stat_result | None:
    try:
        return os.lstat(path)
    except OSError:
        return None


def _read(path: str) -> bytes | None:
    # Linux has both flags; the marker is never read elsewhere.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptor = os.open(path, flags)
    except OSError:
        return None
    try:
        return os.read(descriptor, _READ_MAX)
    except OSError:
        return None
    finally:
        os.close(descriptor)


def _ancestors(path: str) -> list[str]:
    found = []
    folder = os.path.dirname(path)
    while True:
        found.append(folder)
        parent = os.path.dirname(folder)
        if parent == folder:
            return found
        folder = parent


def is_hosted(read: Callable[[str], bytes | None] = _read) -> bool:
    """Whether the host is in a hosted sandbox: the rule of the module's docstring, on the
    system as it is now."""
    marker = _lstat(MARKER)
    if marker is None:
        return False
    folders = _ancestors(MARKER)
    writable = os.access(MARKER, os.W_OK) or os.access(folders[0], os.W_OK)
    return judge(
        platform=sys.platform,
        euid=os.geteuid(),
        marker=marker,
        parents=[_lstat(folder) for folder in folders],
        content=read(MARKER),
        writable=writable,
    )
