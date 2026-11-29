"""``lucille-host uninstall-data --yes`` (decisions/0002 section 17, spec/CLI.md section 7): it
deletes the profile's keyring items, then its folders, and only that profile's; it refuses while
``run`` or ``pair`` of the profile runs, and while the profile holds a pair or work rooms over one,
deleting nothing then; and it can be run again on a profile with nothing left."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from keyring.backends.fail import Keyring as FailKeyring
from keyring.errors import PasswordDeleteError

from lucille_host import cli, credentials, loop, paths, rooms, runs, store
from lucille_host import state as host_state
from tests._host import HostEnv, lock_held
from tests._keyring import MemoryKeyring

SECRET = "correct-horse-battery-staple"


def _main(argv: list[str], monkeypatch: pytest.MonkeyPatch, stdin: str = "") -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    return cli.main(argv)


def _objects(out: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in out.splitlines()]


def _records(top: Path) -> dict[Path, bytes]:
    """Every run record under ``top``, by path, with what it holds."""
    return {found: found.read_bytes() for found in top.rglob(runs.FILE)}


def _fill(profile: str, monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    """A profile with a credential, a folder, a pause and a pair item in the keyring."""
    folder.mkdir(exist_ok=True)
    argv = ["--profile", profile, "credential", "set", "gmail", "default"]
    assert _main([*argv, "--host", "imap.gmail.com", "--value-stdin"], monkeypatch, SECRET) == 0
    assert _main(["--profile", profile, "roots", "add", "docs", str(folder)], monkeypatch) == 0
    assert _main(["--profile", profile, "pause"], monkeypatch) == 0
    dirs = paths.dirs(profile)
    store.Item(dirs.state, profile).change(lambda doc: doc["shared"].update({"x": 1}))


def test_it_deletes_the_profiles_items_and_folders_and_no_other_profiles(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    _fill("mac-app", monkeypatch, tmp_path / "docs")
    _fill("default", monkeypatch, tmp_path / "docs")
    mine = paths.dirs("mac-app")
    other = paths.dirs("default")
    for service in store.OWNED_SERVICES:
        assert (service, "mac-app") in memory_keyring.items
    capsys.readouterr()

    assert _main(["--profile", "mac-app", "--json", "uninstall-data", "--yes"], monkeypatch) == 0
    said = capsys.readouterr()
    assert _objects(said.out) == [{"v": 1, "type": "uninstalled", "profile": "mac-app"}]
    assert said.err == ""
    assert not mine.config.exists() and not mine.state.exists()
    assert sorted(memory_keyring.items) == sorted((s, "default") for s in store.OWNED_SERVICES)
    # The other profile is as it was.
    assert other.policy_file.exists() and other.state.exists()
    assert credentials.CredentialStore(other.state, "default").value("gmail", "default") == SECRET

    # Again, on a profile with nothing left: done, and it says so again.
    assert _main(["--profile", "mac-app", "uninstall-data", "--yes"], monkeypatch) == 0
    said = capsys.readouterr()
    assert said.out == (
        "uninstalled: profile mac-app's keyring items and folders are removed from this computer\n"
    )
    assert not mine.config.exists() and not mine.state.exists()


def test_the_store_names_every_keyring_service_the_host_keeps_an_item_under() -> None:
    """What uninstall-data deletes is every item the host's stores keep: the pair's and the
    credentials'."""
    assert store.OWNED_SERVICES == (store.SERVICE, credentials.SERVICE)


def test_yes_is_required(
    host_env: HostEnv, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    paths.ensure_dir(host_env.dirs.state)
    with pytest.raises(SystemExit) as info:
        _main(["--json", "uninstall-data"], monkeypatch)
    assert info.value.code == 2
    said = capsys.readouterr()
    assert [o["code"] for o in _objects(said.out)] == ["usage"]
    assert "--yes" in said.err
    assert host_env.dirs.state.exists()


@pytest.mark.parametrize(
    ("lock", "said"),
    [(loop.RUN_LOCK, cli.UNINSTALL_RUNNING), (cli.PAIR_LOCK, cli.UNINSTALL_PAIRING)],
)
def test_it_refuses_while_run_or_pair_holds_its_lock(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    lock: str,
    said: str,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")
    before = dict(memory_keyring.items)
    capsys.readouterr()
    with lock_held(host_env.dirs.state / lock):
        assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    out = capsys.readouterr()
    assert _objects(out.out) == [{"v": 1, "type": "error", "code": "busy", "message": said}]
    assert memory_keyring.items == before
    assert host_env.dirs.policy_file.exists()


def test_it_refuses_while_a_pair_is_held(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")
    monkeypatch.setattr("lucille_host.link.Session.held", lambda _self: ["pair-abcdef"])
    before = dict(memory_keyring.items)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    out = capsys.readouterr()
    message = cli.UNINSTALL_HELD.format(name="pair-abcdef")
    assert _objects(out.out) == [{"v": 1, "type": "error", "code": "held", "message": message}]
    assert memory_keyring.items == before
    assert host_env.dirs.policy_file.exists()


def test_it_refuses_while_work_rooms_over_a_pair_gone_are_held(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")
    left_over = rooms.Record(pair="pair-abcdef", held={"room-1": object()})  # type: ignore[dict-item]
    monkeypatch.setattr("lucille_host.rooms.load", lambda _path: left_over)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    out = capsys.readouterr()
    message = cli.UNINSTALL_ROOMS.format(name="pair-abcdef")
    assert _objects(out.out) == [{"v": 1, "type": "error", "code": "held", "message": message}]
    assert host_env.dirs.policy_file.exists()


def test_an_item_that_cannot_be_deleted_stops_it_before_any_folder(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """keyring says an item it could not delete is not there, as its Keychain backend does for
    every error: the read after it finds the item, and nothing more is deleted."""
    _fill("default", monkeypatch, tmp_path / "docs")

    def refused(_service: str, _username: str) -> None:
        raise PasswordDeleteError("Can't delete password in keychain")

    monkeypatch.setattr(memory_keyring, "delete_password", refused)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    out = capsys.readouterr()
    found = _objects(out.out)
    assert [o["code"] for o in found] == ["store_error"]
    assert found[0]["message"] == "the keyring item lucille-host/default could not be deleted"
    assert SECRET not in out.out + out.err
    assert host_env.dirs.policy_file.exists() and host_env.dirs.state.exists()


def test_a_keyring_error_names_its_class_only(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")

    def failing(_service: str, _username: str) -> None:
        raise OSError(f"the item holds {SECRET}")

    monkeypatch.setattr(memory_keyring, "delete_password", failing)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    out = capsys.readouterr()
    assert _objects(out.out) == [
        {
            "v": 1,
            "type": "error",
            "code": "store_error",
            "message": "the keyring could not be deleted (OSError)",
        }
    ]
    assert SECRET not in out.out + out.err
    assert host_env.dirs.policy_file.exists()


def test_it_refuses_where_the_host_does_not_start(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")
    before = dict(memory_keyring.items)
    monkeypatch.setenv("SWITCHBOARD_URL", "https://hub.example")
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    assert [o["code"] for o in _objects(capsys.readouterr().out)] == ["startup_refused"]
    assert memory_keyring.items == before
    assert host_env.dirs.policy_file.exists()


def _mounted_at(
    monkeypatch: pytest.MonkeyPatch, name: str, when: Callable[[], bool] = lambda: True
) -> None:
    """Make the entry ``name`` of any folder read as on another device than its folder, as a mount
    point is, while ``when()`` holds: a mount with no root and no disk image. Only a read of an
    entry within an open folder (``dir_fd``) is changed, which is how the verb reads each one."""
    real = os.stat

    def stat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        found = real(path, *args, **kwargs)
        if kwargs.get("dir_fd") is not None and os.fsdecode(path) == name and when():
            values = list(found)
            values[2] = found.st_dev + 1  # st_dev
            return os.stat_result(values)
        return found

    monkeypatch.setattr("lucille_host.cli.os.stat", stat)


@pytest.mark.parametrize(("where", "inside"), [("state", ("mnt",)), ("config", ("sub", "mnt"))])
def test_a_mount_inside_a_folder_is_refused_before_anything_is_deleted(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    where: str,
    inside: tuple[str, ...],
) -> None:
    """A folder mounted inside the profile's is outside it: the verb reads both folders through
    first, and refuses ``other_device`` with the keyring items and every file where they were."""
    _fill("default", monkeypatch, tmp_path / "docs")
    mount = getattr(host_env.dirs, where).joinpath(*inside)
    mount.mkdir(parents=True)
    (mount / "sentinel").write_text("outside the profile")
    before = dict(memory_keyring.items)
    _mounted_at(monkeypatch, inside[-1])
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    found = _objects(capsys.readouterr().out)
    assert [o["code"] for o in found] == ["other_device"]
    message = cli.UNINSTALL_OTHER_DEVICE.format(path=mount, folder=getattr(host_env.dirs, where))
    assert found[0]["message"] == message
    assert memory_keyring.items == before
    assert (mount / "sentinel").read_text() == "outside the profile"
    assert host_env.dirs.policy_file.exists()
    assert (host_env.dirs.state / loop.RUN_LOCK).exists()


def test_a_mount_made_after_the_check_stops_the_deletion_there(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A mount made between the check and the deletion: the deletion crosses no device either, so
    nothing on it is deleted, and the message says what may be gone."""
    _fill("default", monkeypatch, tmp_path / "docs")
    mount = host_env.dirs.state / "mnt"
    mount.mkdir()
    (mount / "sentinel").write_text("outside the profile")
    deleted: list[str] = []
    real_delete = store.delete_items

    def delete_items(username: str) -> None:
        real_delete(username)
        deleted.append(username)

    monkeypatch.setattr(store, "delete_items", delete_items)
    _mounted_at(monkeypatch, "mnt", when=lambda: bool(deleted))
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    found = _objects(capsys.readouterr().out)
    message = cli.UNINSTALL_OTHER_DEVICE_LATE.format(path=mount, folder=host_env.dirs.state)
    assert found == [{"v": 1, "type": "error", "code": "other_device", "message": message}]
    assert deleted == ["default"]
    assert (mount / "sentinel").read_text() == "outside the profile"


@pytest.mark.parametrize("where", ["state", "config"])
def test_a_folder_that_is_a_link_is_refused_before_anything_is_deleted(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    where: str,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")
    folder = getattr(host_env.dirs, where)
    target = tmp_path / "elsewhere"
    folder.rename(target)
    folder.symlink_to(target)
    (target / "sentinel").write_text("outside the profile")
    before = dict(memory_keyring.items)
    records = _records(tmp_path)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    found = _objects(capsys.readouterr().out)
    message = cli.UNINSTALL_NOT_A_FOLDER.format(folder=folder)
    assert found == [{"v": 1, "type": "error", "code": "state_invalid", "message": message}]
    assert memory_keyring.items == before
    assert (target / "sentinel").read_text() == "outside the profile"
    assert folder.is_symlink()
    # Nothing is written through the link before the refusal, not even the run record's line.
    assert records and _records(tmp_path) == records


def test_links_inside_are_deleted_and_what_they_name_is_not(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")
    outside = tmp_path / "outside"
    (outside / "sub").mkdir(parents=True)
    (outside / "sub" / "sentinel").write_text("kept")
    (host_env.dirs.state / "to-folder").symlink_to(outside)
    (host_env.dirs.config / "to-file").symlink_to(outside / "sub" / "sentinel")
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 0
    assert not host_env.dirs.state.exists() and not host_env.dirs.config.exists()
    assert (outside / "sub" / "sentinel").read_text() == "kept"


def test_lock_files_go_last(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A command of the profile started while the folders are deleted finds the lock still there,
    and held, until nothing else of its folder is left."""
    _fill("default", monkeypatch, tmp_path / "docs")
    (host_env.dirs.state / "zzz").write_text("after the locks by name")
    unlinked: list[str] = []
    real = os.unlink

    def unlink(path: Any, *args: Any, **kwargs: Any) -> None:
        unlinked.append(os.fsdecode(path))
        real(path, *args, **kwargs)

    monkeypatch.setattr("lucille_host.cli.os.unlink", unlink)
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 0
    locks = {loop.RUN_LOCK, cli.PAIR_LOCK, store.CREDENTIALS_LOCK}
    assert locks <= set(unlinked)
    # "zzz" comes after every lock file by name, and is deleted before any of them.
    assert unlinked.index("zzz") < min(unlinked.index(name) for name in locks)


def test_it_holds_the_credential_stores_lock_while_it_deletes(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """No ``credential`` verb changes the credentials' item while it is deleted: they take the
    same lock."""
    _fill("default", monkeypatch, tmp_path / "docs")
    held: list[Path] = []
    real_lock = store.file_lock

    @contextlib.contextmanager
    def file_lock(path: Path) -> Iterator[None]:
        with real_lock(path):
            held.append(path)
            try:
                yield
            finally:
                held.remove(path)

    seen: list[list[Path]] = []
    real_delete = store.delete_items
    monkeypatch.setattr(store, "file_lock", file_lock)
    monkeypatch.setattr(
        store, "delete_items", lambda username: (seen.append(list(held)), real_delete(username))
    )
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 0
    assert seen == [[host_env.dirs.state / credentials.LOCK]]
    assert credentials.LOCK == store.CREDENTIALS_LOCK


def test_a_waiting_connect_request_goes_with_the_state_folder(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """``pair cancel`` only deletes the request this computer keeps, so the folder's deletion
    drops it as that does."""
    _fill("default", monkeypatch, tmp_path / "docs")
    host_env.dirs.connect_file.write_text("{}")
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 0
    assert [o["type"] for o in _objects(capsys.readouterr().out)] == ["uninstalled"]
    assert not host_env.dirs.connect_file.exists()


def test_it_refuses_while_a_room_is_being_accepted_over_a_pair_gone(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")
    accepting = object()
    left_over = rooms.Record(pair="pair-abcdef", accepting=accepting)  # type: ignore[arg-type]
    monkeypatch.setattr("lucille_host.rooms.load", lambda _path: left_over)
    before = dict(memory_keyring.items)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    message = cli.UNINSTALL_ROOMS.format(name="pair-abcdef")
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "held", "message": message}
    ]
    assert memory_keyring.items == before
    assert host_env.dirs.policy_file.exists()


def test_a_keyring_it_cannot_use_is_refused_in_words_of_its_own(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A profile that keeps its pair in a file (``pair --store-file``), where no keyring can be
    used: the refusal does not point to ``--store-file``, which deletes nothing; and nothing is
    deleted."""
    _fill("default", monkeypatch, tmp_path / "docs")
    host_state.save_host_config(host_env.dirs, host_state.HostConfig(store="file"))
    monkeypatch.setattr("keyring.core._keyring_backend", FailKeyring())
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    found = _objects(capsys.readouterr().out)
    assert [o["code"] for o in found] == ["insecure_keyring"]
    assert found[0]["message"].endswith(store.UNINSTALL_REFUSAL)
    assert "--store-file" not in found[0]["message"]
    assert host_env.dirs.policy_file.exists() and host_env.dirs.state.exists()


def _bind_mount_table(tmp_path: Path, points: list[Path], device: int) -> Path:
    """A table of mounts (``/proc/self/mountinfo``'s form) that lists a bind mount of another
    folder of the same filesystem at each of ``points``: the same device as the folder around it,
    so that only the table tells it from the profile's own."""
    lines = [f"22 1 {os.major(device)}:{os.minor(device)} / / rw - ext4 /dev/sda1 rw"]
    for number, point in enumerate(points, start=40):
        escaped = os.path.realpath(point).replace("\\", "\\134").replace(" ", "\\040")
        lines.append(
            f"{number} 22 {os.major(device)}:{os.minor(device)} /outside/dir {escaped} "
            "rw,relatime shared:1 - ext4 /dev/sda1 rw"
        )
    tmp_path.mkdir(exist_ok=True)
    table = tmp_path / "mountinfo"
    table.write_text("\n".join(lines) + "\n")
    return table


@pytest.mark.parametrize(
    ("where", "inside"), [("state", ("bm",)), ("config", ("a", "b", "bm")), ("state", ())]
)
def test_a_bind_mount_of_the_same_filesystem_is_refused_before_anything_is_deleted(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    where: str,
    inside: tuple[str, ...],
) -> None:
    """A bind mount shows another folder of the same filesystem: its device is the folder's own,
    so the device check cannot see it, and the table of mounts does. A mount point at a folder
    itself is refused too."""
    _fill("default", monkeypatch, tmp_path / "docs")
    folder = getattr(host_env.dirs, where)
    point = folder.joinpath(*inside)
    point.mkdir(parents=True, exist_ok=True)
    (point / "sentinel").write_text("outside the profile")
    table = _bind_mount_table(tmp_path, [point], os.stat(folder).st_dev)
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(table))
    before = dict(memory_keyring.items)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    message = cli.UNINSTALL_MOUNTED.format(point=os.path.realpath(point), folder=folder)
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "other_device", "message": message}
    ]
    assert memory_keyring.items == before
    assert (point / "sentinel").read_text() == "outside the profile"
    assert host_env.dirs.policy_file.exists()


def test_a_bind_mount_made_after_the_check_is_refused_before_any_folder(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")
    point = host_env.dirs.state / "bm"
    point.mkdir()
    (point / "sentinel").write_text("outside the profile")
    table = _bind_mount_table(tmp_path, [point], os.stat(host_env.dirs.state).st_dev)
    empty = _bind_mount_table(tmp_path / "empty", [], os.stat(host_env.dirs.state).st_dev)
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(empty))
    real_delete = store.delete_items

    def delete_items(username: str) -> None:
        real_delete(username)
        monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(table))

    monkeypatch.setattr(store, "delete_items", delete_items)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    message = cli.UNINSTALL_MOUNTED_LATE.format(
        point=os.path.realpath(point), folder=host_env.dirs.state
    )
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "other_device", "message": message}
    ]
    assert (point / "sentinel").read_text() == "outside the profile"
    assert host_env.dirs.policy_file.exists()


def test_where_the_table_must_be_read_and_cannot_be_nothing_is_removed(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """On Linux, a table that cannot be read hides any bind mount: refused, not skipped."""
    _fill("default", monkeypatch, tmp_path / "docs")
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "no-such-table"))
    monkeypatch.setattr(cli, "MOUNT_TABLE_SYSTEMS", frozenset({paths.os_family()}))
    before = dict(memory_keyring.items)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "other_device", "message": cli.UNINSTALL_NO_TABLE}
    ]
    assert memory_keyring.items == before
    assert host_env.dirs.policy_file.exists()


def test_the_table_is_read_on_linux_only_where_none_can_be_read() -> None:
    assert frozenset({"linux"}) == cli.MOUNT_TABLE_SYSTEMS


def test_a_folder_that_opens_on_another_device_is_refused(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A folder swapped for a mount between its ``stat`` and its ``open``: the descriptor's own
    device is checked too."""
    _fill("default", monkeypatch, tmp_path / "docs")
    inner = host_env.dirs.state / "inner"
    inner.mkdir()
    swapped = os.stat(inner).st_ino
    real = os.fstat

    def fstat(descriptor: int) -> os.stat_result:
        found = real(descriptor)
        if found.st_ino == swapped:
            values = list(found)
            values[2] = found.st_dev + 1  # st_dev
            return os.stat_result(values)
        return found

    monkeypatch.setattr("lucille_host.cli.os.fstat", fstat)
    before = dict(memory_keyring.items)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    found = _objects(capsys.readouterr().out)
    assert [o["code"] for o in found] == ["other_device"]
    assert found[0]["message"] == cli.UNINSTALL_OTHER_DEVICE.format(
        path=inner, folder=host_env.dirs.state
    )
    assert memory_keyring.items == before


def test_a_failure_after_the_keyring_is_cleared_says_what_may_be_gone(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    _fill("default", monkeypatch, tmp_path / "docs")
    stuck = host_env.dirs.state / "deep"
    stuck.mkdir()
    (stuck / "f").write_text("x")
    real = os.unlink

    def unlink(path: Any, *args: Any, **kwargs: Any) -> None:
        if os.fsdecode(path) == "f":
            raise PermissionError(1, "Operation not permitted")
        real(path, *args, **kwargs)

    monkeypatch.setattr("lucille_host.cli.os.unlink", unlink)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    message = cli.UNINSTALL_FAILED_LATE.format(reason="Operation not permitted", path=stuck / "f")
    # A refusal of the permissions names `profile check`, as any verb's does (main), whole path
    # and cause kept.
    message += f"; {cli.PROFILE_DENIED}"
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "os_error", "message": message}
    ]


def test_every_lock_file_of_both_folders_goes_after_everything_else(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The state folder, with ``run``'s lock, is not deleted while the config folder still holds
    anything but its own lock: a command started then finds every lock still there. On macOS the
    state folder is inside the config folder, and "zzz" comes after it by name."""
    _fill("default", monkeypatch, tmp_path / "docs")
    (host_env.dirs.config / "zzz").write_text("after the state folder by name")
    unlinked: list[str] = []
    real = os.unlink

    def unlink(path: Any, *args: Any, **kwargs: Any) -> None:
        unlinked.append(os.fsdecode(path))
        real(path, *args, **kwargs)

    monkeypatch.setattr("lucille_host.cli.os.unlink", unlink)
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 0
    locks = [i for i, name in enumerate(unlinked) if name.endswith(".lock")]
    others = [i for i, name in enumerate(unlinked) if not name.endswith(".lock")]
    assert {host_env.dirs.policy_file.name, "zzz"} <= set(unlinked)
    assert locks and others and max(others) < min(locks)
    assert not host_env.dirs.config.exists() and not host_env.dirs.state.exists()


def _parent_elsewhere(monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    """Make the folder above ``folder`` (``folder/..``) read as on another device than ``folder``:
    a disk mounted at the profile's folder itself, as on macOS, where no table of mounts is read.
    Only that read is changed, so a comparison with ``folder`` itself instead finds nothing."""
    real = os.stat
    above = os.path.join(folder, os.pardir)

    def stat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        found = real(path, *args, **kwargs)
        if kwargs.get("dir_fd") is None and os.fspath(path) == above:
            values = list(found)
            values[2] = found.st_dev + 1  # st_dev
            return os.stat_result(values)
        return found

    monkeypatch.setattr("lucille_host.cli.os.stat", stat)


@pytest.mark.parametrize("where", ["state", "config"])
def test_a_disk_mounted_at_a_folder_itself_is_refused_before_anything_is_deleted(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    where: str,
) -> None:
    """Every entry is on the folder's own device then, so only the folder above tells: with no
    table of mounts read (macOS), the folder's device is checked against its parent's."""
    _fill("default", monkeypatch, tmp_path / "docs")
    folder = getattr(host_env.dirs, where)
    (folder / "sentinel").write_text("on the disk")
    # The disk shows files of its own, and no lock file of the profile's at its top.
    locks = list(folder.glob("*.lock"))
    assert locks
    for lock in locks:
        lock.unlink()
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "no-such-table"))
    monkeypatch.setattr(cli, "MOUNT_TABLE_SYSTEMS", frozenset())
    _parent_elsewhere(monkeypatch, folder)
    before = dict(memory_keyring.items)
    records = _records(tmp_path)
    on_the_disk = {found.relative_to(folder) for found in folder.rglob("*")}
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    message = cli.UNINSTALL_FOLDER_MOUNTED.format(folder=folder)
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "other_device", "message": message}
    ]
    assert memory_keyring.items == before
    # The check writes nothing on the disk it checks before it decides, the run record included,
    # and no lock file: it is refused before the locks are taken.
    assert records and _records(tmp_path) == records
    assert {found.relative_to(folder) for found in folder.rglob("*")} == on_the_disk
    assert (folder / "sentinel").read_text() == "on the disk"
    assert host_env.dirs.policy_file.exists()


def _after_the_keyring(monkeypatch: pytest.MonkeyPatch, then: Callable[[], None]) -> None:
    """Run ``then`` once the keyring items are deleted: between the check and the folders'
    deletion."""
    real_delete = store.delete_items

    def delete_items(username: str) -> None:
        real_delete(username)
        then()

    monkeypatch.setattr(store, "delete_items", delete_items)


def _swap(path: Path, aside: Path) -> Path:
    """Put another folder at ``path``, as a disk mounted there would show, with a ``state``
    folder and a file of its own; the folder that was there goes to ``aside``, as a mount covers
    it. The other folder's file, which must survive."""
    path.rename(aside)
    kept = path / "state" / "keep" / "f"
    kept.parent.mkdir(parents=True)
    kept.write_text("on the disk")
    return kept


def test_a_disk_mounted_at_the_config_folder_after_the_check_deletes_nothing_through_it(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """The review's race at 1c4663e: on macOS the state folder is inside the config folder, so a
    disk mounted at the config folder since the check shows a state folder of its own, on its own
    device, whose parent is the disk's root. Every folder is found again by identity, through the
    descriptor it is deleted with, before any is deleted."""
    _fill("default", monkeypatch, tmp_path / "docs")
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "no-such-table"))
    monkeypatch.setattr(cli, "MOUNT_TABLE_SYSTEMS", frozenset())
    config = host_env.dirs.config
    kept: list[Path] = []
    _after_the_keyring(monkeypatch, lambda: kept.append(_swap(config, tmp_path / "covered")))
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    # The first folder found changed: on macOS the state folder, inside the config folder.
    first = host_env.dirs.state if host_env.dirs.state.is_relative_to(config) else config
    message = cli.UNINSTALL_CHANGED_LATE.format(folder=first)
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "other_device", "message": message}
    ]
    assert kept[0].read_text() == "on the disk"
    # The profile's own folder, covered, was not touched either.
    assert (tmp_path / "covered" / host_env.dirs.policy_file.name).exists()


@pytest.mark.parametrize("away", [False, True], ids=["beside", "away"])
@pytest.mark.parametrize("where", ["state", "config"])
def test_a_folder_moved_once_emptied_is_left_and_the_message_says_what_is_gone(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    where: str,
    away: bool,
) -> None:
    """The last step, removing an emptied folder from the folder above it, finds another folder
    at its place (one moved there, or a disk mounted there, since): that one is left, and so is the
    emptied folder; the message says that what the folders held is gone, not that nothing was
    touched. Beside: moved within the folder above, so that the entry found there is another
    folder, as a disk mounted at it would show. Away: moved to another folder, whose entry of that
    name is not there."""
    _fill("default", monkeypatch, tmp_path / "docs")
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "no-such-table"))
    monkeypatch.setattr(cli, "MOUNT_TABLE_SYSTEMS", frozenset())
    folder = getattr(host_env.dirs, where)
    aside = (tmp_path if away else folder.parent) / "aside"
    real_walk = cli._walk_folder

    def walk(descriptor: int, at: Path, device: int, **kwargs: Any) -> None:
        real_walk(descriptor, at, device, **kwargs)
        if at == folder and kwargs.get("delete") and not kwargs.get("keep"):
            folder.rename(aside)
            folder.mkdir()
            (folder / "f").write_text("at its place now")

    monkeypatch.setattr("lucille_host.cli._walk_folder", walk)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    message = cli.UNINSTALL_MOVED_LATE.format(folder=folder)
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "other_device", "message": message}
    ]
    assert "No folder was touched" not in message
    assert "all its folders held" in message
    assert memory_keyring.items == {}
    # The emptied folder is left, and so is what is at its place now.
    assert aside.is_dir() and list(aside.iterdir()) == []
    assert (folder / "f").read_text() == "at its place now"


def test_the_other_folder_is_untouched_when_one_is_refused_late_on_the_linux_layout(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """On Linux the profile's folders are apart, so a disk mounted at the config folder after the
    check covers nothing of the state folder. Every folder is found again before any is deleted,
    so the state folder, found first and unchanged, keeps all it holds: a deletion that opened and
    emptied each folder in turn would have emptied it before the config folder was refused."""
    monkeypatch.setattr("lucille_host.paths.os_family", lambda platform=None: "linux")
    dirs = paths.dirs()
    assert not dirs.state.is_relative_to(dirs.config)
    _fill("default", monkeypatch, tmp_path / "docs")
    # After the profile is filled: `roots add` reads the table of mounts on Linux (`on_proc`).
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "no-such-table"))
    monkeypatch.setattr(cli, "MOUNT_TABLE_SYSTEMS", frozenset())
    held = {
        found.relative_to(dirs.state): found.read_bytes()
        for found in dirs.state.rglob("*")
        if found.is_file() and found.name != runs.FILE
    }
    assert held
    kept: list[Path] = []
    _after_the_keyring(monkeypatch, lambda: kept.append(_swap(dirs.config, tmp_path / "covered")))
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    message = cli.UNINSTALL_CHANGED_LATE.format(folder=dirs.config)
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "other_device", "message": message}
    ]
    assert kept[0].read_text() == "on the disk"
    assert (tmp_path / "covered" / dirs.policy_file.name).exists()
    # The state folder, the other folder, holds all it held.
    for name, content in held.items():
        assert (dirs.state / name).read_bytes() == content


@pytest.mark.parametrize("where", ["parent", "outside", "outside-no-search"])
def test_a_folder_above_that_may_not_be_read_is_no_failure(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    where: str,
) -> None:
    """A folder above a profile's folder that this user may not read, such as one of mode 0711
    owned by another user, is no failure: it is opened for search only, at the check and at the
    deletion alike. Parent: the folder each profile's folder is removed from. Outside: the
    profile's folders outside the home folder (XDG_CONFIG_HOME and XDG_STATE_HOME, on the Linux
    layout), whose identities are kept up to the root. With no flag to open for search only, the
    identities stop below that folder, and the deletion goes on all the same."""
    if where.startswith("outside"):
        monkeypatch.setattr("lucille_host.paths.os_family", lambda platform=None: "linux")
        top = tmp_path / "srv" / "u"
        monkeypatch.setenv("XDG_CONFIG_HOME", str(top / "config"))
        monkeypatch.setenv("XDG_STATE_HOME", str(top / "state"))
    if where == "outside-no-search":
        monkeypatch.setattr(cli, "_ABOVE_FLAGS", cli._FOLDER_FLAGS)
    dirs = paths.dirs()
    folders = {dirs.state, dirs.config}
    _fill("default", monkeypatch, tmp_path / "docs")
    # After the profile is filled: `roots add` reads the table of mounts on Linux (`on_proc`).
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "no-such-table"))
    monkeypatch.setattr(cli, "MOUNT_TABLE_SYSTEMS", frozenset())
    unread = (
        {tmp_path / "srv"}
        if where.startswith("outside")
        else {folder.parent for folder in folders} - folders
    )
    capsys.readouterr()
    try:
        for folder in unread:
            folder.chmod(0o311)
        assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 0
    finally:
        for folder in unread:
            folder.chmod(0o700)
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "uninstalled", "profile": "default"}
    ]
    assert not dirs.config.exists() and not dirs.state.exists()
    assert memory_keyring.items == {}


def test_the_identities_are_kept_past_a_folder_that_may_not_be_read(tmp_path: Path) -> None:
    """Up to the root, past a folder of mode 0311: each folder above is opened for search only."""
    inner = tmp_path / "srv" / "u" / "profile"
    inner.mkdir(parents=True)
    descriptor = os.open(inner, cli._FOLDER_FLAGS)
    try:
        (tmp_path / "srv").chmod(0o311)
        chain = cli._chain(descriptor, None)
    finally:
        (tmp_path / "srv").chmod(0o700)
        os.close(descriptor)
    root = os.stat("/")
    srv = os.stat(tmp_path / "srv")
    assert (srv.st_dev, srv.st_ino) in chain
    assert chain[-1] == (root.st_dev, root.st_ino)


def test_a_disk_mounted_at_a_folder_above_after_the_check_deletes_nothing_through_it(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A disk mounted at the ``lucille-host`` folder above the profile's since the check shows a
    profile folder of its own at the same path: the folder's identity tells it apart."""
    _fill("default", monkeypatch, tmp_path / "docs")
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "no-such-table"))
    monkeypatch.setattr(cli, "MOUNT_TABLE_SYSTEMS", frozenset())
    config = host_env.dirs.config
    above = config.parent
    kept: list[Path] = []

    def mount_above() -> None:
        above.rename(tmp_path / "covered")
        file = config / "state" / "keep" / "f"
        file.parent.mkdir(parents=True)
        file.write_text("on the disk")
        kept.append(file)

    _after_the_keyring(monkeypatch, mount_above)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    found = _objects(capsys.readouterr().out)
    assert [o["code"] for o in found] == ["other_device"]
    assert found[0]["message"] in {
        cli.UNINSTALL_CHANGED_LATE.format(folder=folder)
        for folder in (host_env.dirs.state, host_env.dirs.config)
    }
    assert kept[0].read_text() == "on the disk"


@pytest.mark.parametrize("layout", ["native", "linux"])
def test_a_folder_moved_under_a_new_folder_above_after_the_check_is_refused_before_any_folder(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    layout: str,
) -> None:
    """The review's probe at 767c6a6: since the check, the folder above the config folder is
    renamed, a new folder is made in its place, and the config folder is moved into it. The path
    reaches the very folder the check saw, but not through the folder above it the check saw: the
    identities of the folders above are compared too (:func:`cli._reopen`), so this is refused
    before any folder is deleted, and every file of both folders is left."""
    if layout == "linux":
        monkeypatch.setattr("lucille_host.paths.os_family", lambda platform=None: "linux")
    dirs = paths.dirs()
    _fill("default", monkeypatch, tmp_path / "docs")
    # After the profile is filled: `roots add` reads the table of mounts on Linux (`on_proc`).
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "no-such-table"))
    monkeypatch.setattr(cli, "MOUNT_TABLE_SYSTEMS", frozenset())
    config = dirs.config
    above = config.parent
    assert above != paths.home()

    def held() -> dict[Path, bytes]:
        return {
            found: found.read_bytes()
            for folder in (dirs.state, dirs.config)
            for found in folder.rglob("*")
            if found.is_file() and found.name != runs.FILE
        }

    before = held()
    assert any(found.is_relative_to(dirs.state) for found in before)
    assert any(found.is_relative_to(dirs.config) for found in before)
    seen: list[os.stat_result] = []

    def move_under_a_new_folder() -> None:
        seen.append(os.stat(config))
        above.rename(tmp_path / "above-renamed")
        above.mkdir()
        (tmp_path / "above-renamed" / config.name).rename(config)

    _after_the_keyring(monkeypatch, move_under_a_new_folder)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    # The very folder the check saw is at the path, under another folder above it.
    now = os.stat(config)
    assert (now.st_dev, now.st_ino) == (seen[0].st_dev, seen[0].st_ino)
    # The first folder found changed: on macOS the state folder, inside the config folder.
    first = dirs.state if dirs.state.is_relative_to(config) else config
    message = cli.UNINSTALL_CHANGED_LATE.format(folder=first)
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "other_device", "message": message}
    ]
    assert memory_keyring.items == {}
    # Nothing either folder held is gone or changed: only the verb's own lock files are new.
    assert before.items() <= held().items()


def test_a_folder_swapped_for_a_link_during_the_deletion_is_not_followed(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A folder inside the profile's swapped for a symbolic link to an outside folder right after
    the walk read it: the folder is opened without following a link (``O_NOFOLLOW``), so the
    deletion stops there, and nothing outside is deleted."""
    _fill("default", monkeypatch, tmp_path / "docs")
    inner = host_env.dirs.state / "x" / "y"
    inner.mkdir(parents=True)
    (inner / "own").write_text("the profile's")
    outside = tmp_path / "outside" / "dir"
    (outside / "deep").mkdir(parents=True)
    (outside / "deep" / "sentinel").write_text("outside the profile")
    deleting: list[bool] = []
    _after_the_keyring(monkeypatch, lambda: deleting.append(True))
    real = os.stat

    def stat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        found = real(path, *args, **kwargs)
        if deleting and kwargs.get("dir_fd") is not None and os.fsdecode(path) == "y":
            deleting.clear()
            inner.rename(inner.with_name("y-aside"))
            inner.symlink_to(outside)
        return found

    monkeypatch.setattr("lucille_host.cli.os.stat", stat)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    assert [o["code"] for o in _objects(capsys.readouterr().out)] == ["os_error"]
    assert (outside / "deep" / "sentinel").read_text() == "outside the profile"


def _table_of(tmp_path: Path, points: list[str], device: int) -> None:
    """A table of mounts listing exactly ``points``, as written, all of ``device``."""
    lines = [f"22 1 {os.major(device)}:{os.minor(device)} / / rw - ext4 /dev/sda1 rw"]
    for number, point in enumerate(points, start=40):
        lines.append(
            f"{number} 22 {os.major(device)}:{os.minor(device)} /x {point} rw shared:1 - ext4 "
            "/dev/sda1 rw"
        )
    (tmp_path / "mountinfo").write_text("\n".join(lines) + "\n")


def test_a_mount_at_a_sibling_whose_name_starts_with_the_folders_is_not_inside_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``/a/bc`` is not under ``/a/b``: a mount at a sibling profile's folder, whose name the
    folder's begins, is not this profile's, and is no reason to refuse."""
    folder = tmp_path / "real" / "prof"
    folder.mkdir(parents=True)
    real = os.path.realpath(folder)
    _table_of(tmp_path, [real + "2", real + "-x", real[:-1]], os.stat(folder).st_dev)
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "mountinfo"))
    cli._check_mounts([folder])
    _table_of(tmp_path, [real + "/bm"], os.stat(folder).st_dev)
    with pytest.raises(cli._Refused) as refused:
        cli._check_mounts([folder])
    assert refused.value.code == "other_device"


def test_a_folder_reached_through_a_link_is_compared_by_its_real_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The table names mount points by their real path; a HOME that is a symbolic link names the
    profile's folder by another. The folder is resolved before it is compared, so the mount is
    found."""
    (tmp_path / "real" / "prof" / "bm").mkdir(parents=True)
    (tmp_path / "link").symlink_to(tmp_path / "real")
    folder = tmp_path / "link" / "prof"
    point = os.path.realpath(tmp_path / "real" / "prof" / "bm")
    assert not point.startswith(str(folder))
    _table_of(tmp_path, [point], os.stat(folder).st_dev)
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "mountinfo"))
    with pytest.raises(cli._Refused) as refused:
        cli._check_mounts([folder])
    assert refused.value.code == "other_device"
    assert str(refused.value) == cli.UNINSTALL_MOUNTED.format(point=point, folder=folder)


@pytest.mark.parametrize("what", ["folder", "dangling link"])
def test_a_folder_absent_at_the_check_and_there_since_is_refused_before_any_folder(
    host_env: HostEnv,
    memory_keyring: MemoryKeyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    what: str,
) -> None:
    """Both folders are there once the locks are taken (the policy lock is in the config folder),
    so a folder is absent at the check only where it is removed after that. Something at its place
    since, a folder or a symbolic link naming nothing, is refused before any folder is deleted:
    on the Linux layout, the state folder keeps all it held, and what is at the config folder's
    place is left."""
    monkeypatch.setattr("lucille_host.paths.os_family", lambda platform=None: "linux")
    dirs = paths.dirs()
    _fill("default", monkeypatch, tmp_path / "docs")
    # After the profile is filled: `roots add` reads the table of mounts on Linux (`on_proc`).
    monkeypatch.setattr("lucille_host.mounts.MOUNTINFO", str(tmp_path / "no-such-table"))
    monkeypatch.setattr(cli, "MOUNT_TABLE_SYSTEMS", frozenset())
    held = {
        found.relative_to(dirs.state): found.read_bytes()
        for found in dirs.state.rglob("*")
        if found.is_file() and found.name != runs.FILE
    }
    assert held
    real_load = rooms.load

    def load(path: Path) -> rooms.Record:
        # Under the locks, right before the check: the config folder is removed.
        shutil.rmtree(dirs.config)
        return real_load(path)

    monkeypatch.setattr("lucille_host.rooms.load", load)

    def appear() -> None:
        if what == "folder":
            dirs.config.mkdir()
            (dirs.config / "f").write_text("there since")
        else:
            dirs.config.symlink_to(tmp_path / "nothing-here")

    _after_the_keyring(monkeypatch, appear)
    capsys.readouterr()
    assert _main(["--json", "uninstall-data", "--yes"], monkeypatch) == 1
    message = cli.UNINSTALL_CHANGED_LATE.format(folder=dirs.config)
    assert _objects(capsys.readouterr().out) == [
        {"v": 1, "type": "error", "code": "other_device", "message": message}
    ]
    assert memory_keyring.items == {}
    for name, content in held.items():
        assert (dirs.state / name).read_bytes() == content
    if what == "folder":
        assert (dirs.config / "f").read_text() == "there since"
    else:
        assert dirs.config.is_symlink()


def test_the_search_flag_is_o_path_where_the_system_has_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("os.O_PATH", 0x10000000, raising=False)
    monkeypatch.setattr("os.O_SEARCH", 0x20000000, raising=False)
    assert cli._search_flag() == 0x10000000


def test_the_search_flag_is_o_search_where_the_system_has_no_o_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """macOS: no O_PATH, and O_SEARCH."""
    monkeypatch.delattr("os.O_PATH", raising=False)
    monkeypatch.setattr("os.O_SEARCH", 0x20000000, raising=False)
    assert cli._search_flag() == 0x20000000


def test_the_search_flag_is_o_rdonly_where_the_system_has_neither(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Folders above are opened for reading then, and the chain of identities stops below one
    that may not be read (`test_a_folder_above_that_may_not_be_read_is_no_failure`)."""
    monkeypatch.delattr("os.O_PATH", raising=False)
    monkeypatch.delattr("os.O_SEARCH", raising=False)
    assert cli._search_flag() == os.O_RDONLY


@pytest.mark.skipif(sys.platform != "darwin", reason="the flag macOS has")
def test_on_macos_folders_above_are_opened_with_o_search() -> None:
    assert cli._ABOVE_FLAGS == os.O_SEARCH | os.O_DIRECTORY | os.O_NOFOLLOW


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the flag Linux has")
def test_on_linux_folders_above_are_opened_with_o_path() -> None:
    assert cli._ABOVE_FLAGS == os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW
