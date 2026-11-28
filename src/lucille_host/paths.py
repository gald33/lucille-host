"""Where the host keeps its files: one config directory and one state directory per profile.

- Linux: ``$XDG_CONFIG_HOME/lucille-host/<profile>`` (default ``~/.config``) and
  ``$XDG_STATE_HOME/lucille-host/<profile>`` (default ``~/.local/state``). An XDG variable that is
  not an absolute path is ignored, as the XDG spec says.
- macOS: ``~/Library/Application Support/lucille-host/<profile>``, with the state in its ``state``
  subdirectory.

The folders above those, one per kind of directory, hold every profile's files: :attr:`Dirs.own`.

The profile is ``default`` unless ``--profile <name>`` names another, so that two computers can be
simulated on one machine. Every directory the host creates is mode 0700.
"""

from __future__ import annotations

import os
import re
import stat
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

__all__ = [
    "DEFAULT_PROFILE",
    "Dirs",
    "UnsupportedPlatform",
    "dirs",
    "ensure_dir",
    "foreign",
    "home",
    "os_family",
    "valid_profile",
]

APP: Final = "lucille-host"
DEFAULT_PROFILE: Final = "default"
_PROFILE = re.compile(r"[a-z][a-z0-9_-]{0,31}", re.ASCII)


class UnsupportedPlatform(RuntimeError):
    """The host runs on Linux and macOS only."""


def os_family(platform: str | None = None) -> str:
    """``linux`` or ``macos``, by ``sys.platform``; anything else is refused."""
    name = sys.platform if platform is None else platform
    if name.startswith("linux"):
        return "linux"
    if name == "darwin":
        return "macos"
    raise UnsupportedPlatform(f"lucille-host runs on Linux and macOS, not {name}")


def valid_profile(name: str) -> bool:
    return _PROFILE.fullmatch(name) is not None


@dataclass(frozen=True)
class Dirs:
    config: Path
    state: Path

    @property
    def profile(self) -> str:
        """The profile's name: the last part of the config directory, on both systems."""
        return self.config.name

    @property
    def policy_file(self) -> Path:
        return self.config / "policy.toml"

    @property
    def previous_policy_file(self) -> Path:
        """The last policy a pairing set aside, kept for ``policy previous``."""
        return self.config / "policy.previous.toml"

    @property
    def invalid_policy_file(self) -> Path:
        """The last invalid policy file ``policy reset`` set aside. Nothing reads it."""
        return self.config / "policy.invalid.toml"

    @property
    def gate_file(self) -> Path:
        """The local gate of the pair being made or held (``gate.py``)."""
        return self.state / "pair.json"

    @property
    def connect_file(self) -> Path:
        """The Connect request this computer is waiting on (``connecting.py``)."""
        return self.state / "connect.json"

    @property
    def rooms_file(self) -> Path:
        """The offers, the work rooms held and the rooms left (``rooms.py``)."""
        return self.state / "rooms.json"

    @property
    def journal_file(self) -> Path:
        """Each request read, what was decided and whether its reply was sent (``journal.py``)."""
        return self.state / "journal.json"

    @property
    def cursors_file(self) -> Path:
        """How far each work room has been read (``loop.py``)."""
        return self.state / "cursors.json"

    @property
    def status_file(self) -> Path:
        """What a running ``lucille-host run`` last saw of the hub and its rooms (``loop.py``)."""
        return self.state / "status.json"

    @property
    def last_version_file(self) -> Path:
        """The newest release that has started ``run`` on this profile (``loop.py``)."""
        return self.state / "last_version.json"

    @property
    def host_file(self) -> Path:
        """Which store the pair is kept in, and the loopback hub, if one is configured."""
        return self.config / "host.json"

    @property
    def runtime(self) -> Path:
        """The private folder the host gives Switchboard as ``XDG_RUNTIME_DIR``."""
        return self.state / "run"

    @property
    def store_files(self) -> Path:
        """Where ``--store-file`` keeps the pair and the work rooms' keys, in plain files."""
        return self.state / "pairs"

    @property
    def own(self) -> tuple[Path, ...]:
        """The folders holding the host's own files for every profile: the ``lucille-host``
        folder above the config directory and, unless it is inside that one (as on macOS), the
        one above the state directory. No operation may reach inside them (``containment.py``)."""
        folders = [self.config.parent]
        if not self.state.is_relative_to(self.config.parent):
            folders.append(self.state.parent)
        return tuple(folders)


def home(environ: Mapping[str, str] | None = None) -> Path:
    """The home folder the profile's folders are under: ``$HOME`` where it is an absolute path,
    and otherwise :meth:`Path.home`."""
    env = os.environ if environ is None else environ
    value = env.get("HOME")
    return Path(value) if value and os.path.isabs(value) else Path.home()


def _xdg(environ: Mapping[str, str], name: str, default: Path) -> Path:
    value = environ.get(name)
    return Path(value) if value and os.path.isabs(value) else default


def dirs(
    profile: str = DEFAULT_PROFILE,
    *,
    family: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> Dirs:
    """The directories of one profile. Nothing is created."""
    if not valid_profile(profile):
        raise ValueError(f"a profile name matches {_PROFILE.pattern}")
    env = os.environ if environ is None else environ
    family = os_family() if family is None else family
    home_folder = home(env)
    if family == "macos":
        base = home_folder / "Library" / "Application Support" / APP / profile
        return Dirs(config=base, state=base / "state")
    config = _xdg(env, "XDG_CONFIG_HOME", home_folder / ".config") / APP / profile
    state = _xdg(env, "XDG_STATE_HOME", home_folder / ".local" / "state") / APP / profile
    return Dirs(config=config, state=state)


def foreign(folder: Path) -> bool:
    """Whether something is at ``folder`` that is not a folder of the host's own to write in:
    anything but a folder (a symbolic link included, which is not followed), or a folder on another
    device than the folder above it (``folder/..``, which the system takes across a mount point to
    the folder it is mounted on), that is a disk or a folder mounted at it. False where nothing is
    there. ``uninstall-data`` refuses such a folder (spec/CLI.md section 7), and the run record
    writes nothing for it then (section 16)."""
    try:
        found = os.lstat(folder)
    except FileNotFoundError:
        return False
    if not stat.S_ISDIR(found.st_mode):
        return True
    return os.stat(os.path.join(folder, os.pardir)).st_dev != found.st_dev


def ensure_dir(path: Path) -> Path:
    """Create ``path`` and each missing parent, every one of them mode 0700, and make ``path``
    itself 0700. A parent that already exists keeps its mode."""
    missing = []
    current = path
    while not current.exists():
        missing.append(current)
        current = current.parent
    for directory in reversed(missing):
        try:
            directory.mkdir(mode=0o700)
        except FileExistsError:
            pass
        os.chmod(directory, 0o700)
    os.chmod(path, 0o700)
    return path
