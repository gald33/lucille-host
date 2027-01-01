"""Hosted mode (decisions/0006): when the host is in a hosted sandbox, and shell.run, the one
operation that exists only there."""

from __future__ import annotations

import json
import os
import stat
import sys
import time
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from lucille_host import hosted, spec
from lucille_host.jobs import Job, check, describe_document, process
from lucille_host.ops import MAX_TIMEOUT_S, OPERATIONS, args_valid
from tests._host import MakeContext

SHELL = OPERATIONS["shell.run"]
GOOD = {"root": "work", "cmd": "echo hi", "timeout_s": 5}

linux_only = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux's marker")


def _stat(*, uid: int = 0, mode: int, kind: int) -> os.stat_result:
    return os.stat_result((kind | mode, 1, 1, 1, uid, 0, 0, 0, 0, 0))


FILE_OK = _stat(mode=0o644, kind=stat.S_IFREG)
DIR_OK = _stat(mode=0o755, kind=stat.S_IFDIR)


def _judge(**changes: Any) -> bool:
    given: dict[str, Any] = {
        "platform": "linux",
        "euid": 1000,
        "marker": FILE_OK,
        "parents": [DIR_OK, DIR_OK, DIR_OK],
        "content": hosted.MARKER_LINE + b"\n",
        "writable": False,
    }
    given.update(changes)
    return hosted.judge(**given)


def test_the_rule_holds_when_root_owns_a_marker_nobody_else_can_write() -> None:
    assert _judge()
    assert _judge(content=hosted.MARKER_LINE)  # no trailing newline
    assert _judge(content=hosted.MARKER_LINE + b"\nnotes after the first line\n")


@pytest.mark.parametrize(
    "changes",
    [
        {"platform": "darwin"},
        {"euid": 0},
        {"marker": None},
        {"marker": _stat(uid=1000, mode=0o644, kind=stat.S_IFREG)},
        {"marker": _stat(mode=0o664, kind=stat.S_IFREG)},
        {"marker": _stat(mode=0o646, kind=stat.S_IFREG)},
        {"marker": _stat(mode=0o777, kind=stat.S_IFLNK)},
        {"marker": _stat(mode=0o644, kind=stat.S_IFDIR)},
        {"parents": []},
        {"parents": [DIR_OK, None]},
        {"parents": [DIR_OK, _stat(uid=1000, mode=0o755, kind=stat.S_IFDIR)]},
        {"parents": [DIR_OK, _stat(mode=0o775, kind=stat.S_IFDIR)]},
        {"parents": [DIR_OK, _stat(mode=0o757, kind=stat.S_IFDIR)]},
        {"parents": [DIR_OK, _stat(mode=0o755, kind=stat.S_IFREG)]},
        {"writable": True},
        {"content": None},
        {"content": b""},
        {"content": b"yes\n"},
        {"content": b"x" + hosted.MARKER_LINE},
        {"content": hosted.MARKER_LINE + b"2\n"},
        {"content": b"\n" + hosted.MARKER_LINE},
    ],
)
def test_the_rule_fails_closed(changes: dict[str, Any]) -> None:
    assert not _judge(**changes)


def test_the_marker_is_one_fixed_path() -> None:
    assert hosted.MARKER == "/etc/lucille-host/hosted"


def test_this_computer_is_not_hosted_and_nothing_in_the_environment_changes_that(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert not os.path.exists(hosted.MARKER)
    assert not hosted.is_hosted()
    for name in ("LUCILLE_HOST_HOSTED", "LUCILLE_HOSTED", "HOSTED", "LUCILLE_HOST_MARKER"):
        monkeypatch.setenv(name, "1")
    marker = tmp_path / "hosted"
    marker.write_bytes(hosted.MARKER_LINE + b"\n")
    assert not hosted.is_hosted()


def test_the_marker_is_read_without_following_a_link(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.write_bytes(hosted.MARKER_LINE + b"\n")
    link = tmp_path / "link"
    link.symlink_to(real)
    assert hosted._read(str(real)) == hosted.MARKER_LINE + b"\n"
    assert hosted._read(str(link)) is None


# --- outside a hosted sandbox -------------------------------------------------------------------


def test_shell_run_is_in_the_catalog_and_hosted_only() -> None:
    assert SHELL.hosted_only and SHELL.runs_child and SHELL.uses_root
    assert not SHELL.default_enabled
    assert SHELL.about.sends_file_content
    assert dict(SHELL.argv or {})["linux"] == (
        "/bin/bash",
        "--noprofile",
        "--norc",
        "-c",
        "--",
        "{cmd}",
    )
    assert [op.name for op in OPERATIONS.values() if op.hosted_only] == [
        "shell.run",
        "browser.open",
        "browser.read",
        "browser.act",
        "browser.screenshot",
    ]


def test_shell_run_is_unavailable_here() -> None:
    assert not SHELL.available("linux")
    assert not SHELL.available("macos")


def test_the_hosted_flag_is_in_the_definition_hash() -> None:
    assert SHELL.definition_hash != OPERATIONS["host.sleep"].definition_hash
    definition = SHELL._definition()
    assert definition["hosted_only"] is True
    assert "hosted_only" not in OPERATIONS["files.sha256"]._definition()


def test_a_policy_that_enables_it_here_does_not_run_it(
    make_context: MakeContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[object] = []
    monkeypatch.setattr("lucille_host._exec.run", lambda *a, **k: ran.append(a))
    # Written by hand, as a user (or a program) could write a policy file.
    ctx = make_context(enabled=["host.describe", "shell.run"], roots=["work"])
    assert ctx.policy.enabled_ops == ("host.describe",)
    assert ctx.policy.unavailable == ("shell.run",)
    document = describe_document(ctx)
    assert "hosted" not in document and "shell.run" not in document["enabled_ops"]
    schema = spec.load_schema("host.describe")
    jsonschema.validate(document, schema)
    job = Job(job_id="a" * 8, op="shell.run", args=dict(GOOD))
    assert check(job, ctx) == "not_enabled"
    reply = json.loads(process(job, ctx))
    assert (reply["status"], reply["code"]) == ("refused", "not_enabled")
    assert reply["policy_digest"] == ctx.policy_digest
    assert not ran


def test_effective_policy_drops_shell_run_where_not_hosted(make_context: MakeContext) -> None:
    from lucille_host import policy

    stated = policy.Policy(
        enabled={
            "host.describe": OPERATIONS["host.describe"].definition_hash,
            "shell.run": SHELL.definition_hash,
        },
        roots={},
        log_results=False,
    )
    eff = policy.effective(stated, "linux")
    assert "shell.run" in eff.unavailable and "shell.run" not in eff.enabled_ops


# --- inside one (is_hosted replaced as a whole; the marker itself needs root) ------------------


@pytest.fixture
def in_sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hosted, "is_hosted", lambda read=None: True)


@pytest.fixture
def hosted_ctx(in_sandbox: None, make_context: MakeContext, tmp_path: Path) -> Any:
    root = tmp_path / "work"
    root.mkdir()
    return make_context(
        enabled=["host.describe", "shell.run"],
        roots={"work": root},
        environ={"HOME": str(root)},
    )


def _run(ctx: Any, cmd: str, timeout_s: int = 5, **extra: Any) -> dict[str, Any]:
    args = {"root": "work", "cmd": cmd, "timeout_s": timeout_s, **extra}
    job = Job(job_id="b" * 8, op="shell.run", args=args)
    reply: dict[str, Any] = json.loads(process(job, ctx))
    return reply


@linux_only
def test_it_runs_a_command_in_the_root(hosted_ctx: Any, tmp_path: Path) -> None:
    reply = _run(hosted_ctx, "pwd; echo $HOME; echo err >&2; exit 3")
    root = os.path.realpath(tmp_path / "work")
    assert reply["status"] == "done" and reply["exit_code"] == 3
    assert reply["stdout"] == f"{root}\n{tmp_path / 'work'}\n"
    assert reply["stderr"] == "err\n"


@linux_only
def test_its_environment_is_the_hosts_fixed_one(hosted_ctx: Any) -> None:
    reply = _run(hosted_ctx, "env | sort")
    names = {line.split("=", 1)[0] for line in reply["stdout"].splitlines()}
    assert {"PATH", "HOME", "LANG", "LC_ALL"} <= names
    assert names <= {"PATH", "HOME", "LANG", "LC_ALL", "PWD", "SHLVL", "_", "OLDPWD"}


@linux_only
def test_a_command_that_starts_with_a_dash_is_a_command_not_an_option(hosted_ctx: Any) -> None:
    reply = _run(hosted_ctx, "-x")
    assert reply["status"] == "done" and reply["exit_code"] == 127


@linux_only
def test_it_writes_and_reads_files_in_the_root(hosted_ctx: Any, tmp_path: Path) -> None:
    assert _run(hosted_ctx, "printf abc > note.txt")["exit_code"] == 0
    assert (tmp_path / "work" / "note.txt").read_text() == "abc"
    assert _run(hosted_ctx, "cat note.txt")["stdout"] == "abc"


@linux_only
def test_the_time_limit_is_the_requests_own(hosted_ctx: Any) -> None:
    assert SHELL.timeout({"root": "work", "cmd": "x", "timeout_s": 7}) == 7
    assert SHELL.timeout({"root": "work", "cmd": "x", "timeout_s": MAX_TIMEOUT_S}) == MAX_TIMEOUT_S
    reply = _run(hosted_ctx, "sleep 30", timeout_s=1)
    assert (reply["status"], reply["code"]) == ("failed", "timeout")


@linux_only
def test_a_detached_program_outlives_the_time_limit(hosted_ctx: Any) -> None:
    # THREAT_MODEL.md, CLAIMS.md C19, decisions/0006: only stopping the container ends it.
    folder = Path(_run(hosted_ctx, "pwd")["stdout"].strip())
    cmd = "setsid bash -c 'sleep 2; echo alive > survived' & sleep 30"
    assert _run(hosted_ctx, cmd, timeout_s=1)["code"] == "timeout"
    deadline = time.monotonic() + 20
    while not (folder / "survived").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert (folder / "survived").exists()


@linux_only
def test_output_is_capped_and_redacted_as_every_operations_is(hosted_ctx: Any) -> None:
    reply = _run(hosted_ctx, "head -c 200000 /dev/zero | tr '\\0' a")
    assert reply["stdout_truncated"] is True
    assert len(reply["stdout"]) <= 65536
    secret = "ghp_" + "a1B2c3D4e5" * 4
    reply = _run(hosted_ctx, f"echo {secret}")
    assert secret not in json.dumps(reply)


@pytest.mark.parametrize(
    "args",
    [
        {"root": "work", "cmd": "", "timeout_s": 5},
        {"root": "work", "cmd": "a" * 1025, "timeout_s": 5},
        {"root": "work", "cmd": "a\u0000b", "timeout_s": 5},
        {"root": "work", "cmd": "true", "timeout_s": 0},
        {"root": "work", "cmd": "true", "timeout_s": MAX_TIMEOUT_S + 1},
        {"root": "work", "cmd": "true", "timeout_s": 5.0},
        {"root": "work", "cmd": "true", "timeout_s": True},
        {"root": "work", "cmd": "true"},
        {"cmd": "true", "timeout_s": 5},
        {"root": "work", "cmd": "true", "timeout_s": 5, "path": "x"},
        {"root": "work", "cmd": "true", "timeout_s": 5, "env": {"A": "b"}},
        {"root": "Work", "cmd": "true", "timeout_s": 5},
    ],
)
def test_bad_args_are_refused(args: dict[str, Any]) -> None:
    assert not args_valid(SHELL, args)


def test_the_largest_command_is_accepted() -> None:
    assert args_valid(SHELL, {"root": "work", "cmd": "a" * 1024, "timeout_s": MAX_TIMEOUT_S})


@linux_only
def test_an_unknown_root_is_refused(hosted_ctx: Any) -> None:
    args = {"root": "home", "cmd": "true", "timeout_s": 5}
    reply = json.loads(process(Job(job_id="c" * 8, op="shell.run", args=args), hosted_ctx))
    assert (reply["status"], reply["code"]) == ("refused", "path_outside_root")


@linux_only
def test_describe_says_hosted_and_lists_it(hosted_ctx: Any) -> None:
    document = describe_document(hosted_ctx)
    assert document["hosted"] is True and "shell.run" in document["enabled_ops"]
    jsonschema.validate(document, spec.load_schema("host.describe"))


def test_a_disabled_shell_run_is_refused_even_in_a_sandbox(
    in_sandbox: None, make_context: MakeContext
) -> None:
    ctx = make_context(enabled=["host.describe"], roots=["work"])
    job = Job(job_id="d" * 8, op="shell.run", args=dict(GOOD))
    assert check(job, ctx) == "not_enabled"
