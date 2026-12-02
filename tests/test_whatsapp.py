"""The WhatsApp operations' child (``src/lucille_host/whatsapp.py``).

Every test builds a stand-in for the Mac app's ``ChatStorage.sqlite`` in a temporary folder: the
tables and columns the child reads, in WAL mode as the app keeps it, with made-up chats. Each runs
the child's ``main`` in that folder, or runs the child as a real process there. No test reads a
real WhatsApp database.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from lucille_host import _output, envelope, ops, whatsapp

# Made-up ids: the child must never write one.
ALICE_JID = "15550000001@s.whatsapp.net"
GROUP_JID = "120363000000000001@g.us"
MEMBER_JID = "15550000002@s.whatsapp.net"
MEMBER2_JID = "15550000003@s.whatsapp.net"
# What the app now keeps in a message's own ZPUSHNAME: an encoded record, not a name (the shape
# seen on a real database 2026-12-02; this value is made up). It must never reach a document.
ENCODED_PUSH = "CAEQAhgDIAQoBTAGOAdACEgJUApYC2AM"
JOB_ID = "00000000-0000-4000-8000-000000000141"
SECRET_BLOCK = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n"


def _apple(day: str, seconds: int = 0) -> float:
    return whatsapp._apple(day) + seconds


SCHEMA = """
CREATE TABLE ZWACHATSESSION (
    Z_PK INTEGER PRIMARY KEY, ZCONTACTJID VARCHAR, ZPARTNERNAME VARCHAR,
    ZLASTMESSAGEDATE TIMESTAMP, ZSESSIONTYPE INTEGER, ZUNREADCOUNT INTEGER, ZARCHIVED INTEGER
);
CREATE TABLE ZWAGROUPMEMBER (Z_PK INTEGER PRIMARY KEY, ZMEMBERJID VARCHAR, ZCONTACTNAME VARCHAR);
CREATE TABLE ZWAPROFILEPUSHNAME (Z_PK INTEGER PRIMARY KEY, ZJID VARCHAR, ZPUSHNAME VARCHAR);
CREATE TABLE ZWAMESSAGE (
    Z_PK INTEGER PRIMARY KEY, ZCHATSESSION INTEGER, ZISFROMME INTEGER, ZMESSAGEDATE TIMESTAMP,
    ZTEXT VARCHAR, ZMESSAGETYPE INTEGER, ZGROUPMEMBER INTEGER, ZPUSHNAME VARCHAR,
    ZFROMJID VARCHAR, ZTOJID VARCHAR
);
"""


def _seed(db: sqlite3.Connection) -> None:
    db.executescript(SCHEMA)
    db.executemany(
        "INSERT INTO ZWACHATSESSION VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, ALICE_JID, "Alice", _apple("2026-11-20", 60), 0, 2, 0),
            (2, GROUP_JID, "Hiking club", _apple("2026-11-22"), 1, 0, 0),
            (3, "status@broadcast", "Status", _apple("2026-11-25"), 3, 0, 0),
        ],
    )
    db.execute("INSERT INTO ZWAGROUPMEMBER VALUES (1, ?, 'Dana')", (MEMBER_JID,))
    db.execute("INSERT INTO ZWAGROUPMEMBER VALUES (2, ?, NULL)", (MEMBER2_JID,))
    db.execute("INSERT INTO ZWAPROFILEPUSHNAME VALUES (1, ?, 'Ron')", (MEMBER2_JID,))
    db.executemany(
        "INSERT INTO ZWAMESSAGE VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (10, 1, 0, _apple("2026-11-19"), "Dinner on Friday?", 0, None, "Al", ALICE_JID, None),
            (
                11,
                1,
                1,
                _apple("2026-11-19", 30),
                "Yes, dinner at 8",
                0,
                None,
                None,
                None,
                ALICE_JID,
            ),
            (12, 1, 0, _apple("2026-11-20", 60), "photo caption", 1, None, None, ALICE_JID, None),
            (20, 2, 0, _apple("2026-11-21"), "Trail dinner after?", 0, 1, "D", GROUP_JID, None),
            (21, 2, 0, _apple("2026-11-22"), "Meet at 7", 0, 2, ENCODED_PUSH, GROUP_JID, None),
            (30, 3, 0, _apple("2026-11-25"), "status dinner", 0, None, None, None, None),
        ],
    )


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A folder holding the stand-in database in WAL mode, its log not folded in: the app holds
    it open, so recent messages are in the log, not the database file."""
    root = tmp_path / "group.net.whatsapp.WhatsApp.shared"
    root.mkdir()
    db = sqlite3.connect(root / whatsapp.DATABASE, isolation_level=None)
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("PRAGMA wal_autocheckpoint = 0")
    _seed(db)
    monkeypatch.chdir(root)
    yield root
    db.close()


def _state(tmp_path: Path) -> Path:
    state = tmp_path / "state"
    state.mkdir(mode=0o700, exist_ok=True)
    return state


def _run(tmp_path: Path, operation: str, **args: Any) -> whatsapp.Reply:
    argv = ["--state", str(_state(tmp_path)), "--", operation]
    return whatsapp.main([*argv, json.dumps({"root": "chats", **args})])


def _left_in(tmp_path: Path) -> list[Path]:
    """What the copy folder holds once a child has ended."""
    return sorted((_state(tmp_path) / whatsapp.SCRATCH).rglob("*"))


def _doc(reply: whatsapp.Reply) -> dict[str, Any]:
    assert reply.code == whatsapp.OK, reply.stderr
    assert reply.stderr == b""
    value: dict[str, Any] = json.loads(reply.stdout)
    return value


def _hashes(root: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.iterdir())}


# --- what each operation returns --------------------------------------------------------------


def test_chats_lists_conversations_newest_first_without_status(
    folder: Path, tmp_path: Path
) -> None:
    doc = _doc(_run(tmp_path, "whatsapp.chats"))
    assert doc["total"] == 2 and doc["truncated"] is False
    assert [c["name"] for c in doc["chats"]] == ["Hiking club", "Alice"]
    hiking, alice = doc["chats"]
    assert hiking == {
        "id": 2,
        "name": "Hiking club",
        "kind": "group",
        "last_message_at": "2026-11-22T00:00:00Z",
        "unread": 0,
        "archived": False,
    }
    assert alice["kind"] == "direct" and alice["unread"] == 2


def test_chats_filters_by_name_and_limit(folder: Path, tmp_path: Path) -> None:
    assert [c["id"] for c in _doc(_run(tmp_path, "whatsapp.chats", query="ali"))["chats"]] == [1]
    limited = _doc(_run(tmp_path, "whatsapp.chats", limit=1))
    assert limited["total"] == 2 and len(limited["chats"]) == 1 and limited["truncated"] is True


def test_search_finds_text_in_every_chat_newest_first(folder: Path, tmp_path: Path) -> None:
    doc = _doc(_run(tmp_path, "whatsapp.search", query="DINNER"))
    assert doc["total"] == 3
    assert [m["id"] for m in doc["messages"]] == [20, 11, 10]
    group_message = doc["messages"][0]
    assert group_message == {
        "id": 20,
        "chat": 2,
        "chat_name": "Hiking club",
        "date": "2026-11-21T00:00:00Z",
        "from_me": False,
        "sender": "Dana",
        "kind": "text",
        "text": "Trail dinner after?",
    }
    # A direct chat's sender is the chat; no sender is named.
    assert "sender" not in doc["messages"][2] and doc["messages"][1]["from_me"] is True


def test_sender_is_the_members_name_never_the_messages_push_record(
    folder: Path, tmp_path: Path
) -> None:
    """A member with no contact name is named by their profile's push name, found through their
    JID; the message's own ZPUSHNAME, an encoded record in the app's current form, is never used."""
    doc = _doc(_run(tmp_path, "whatsapp.read", chat=2))
    senders = {m["id"]: m["sender"] for m in doc["messages"]}
    assert senders == {20: "Dana", 21: "Ron"}
    assert ENCODED_PUSH not in json.dumps(doc)


def test_sender_is_null_without_a_profile_name(folder: Path, tmp_path: Path) -> None:
    """With no profile push name for the member, the sender is null, never the message's record."""
    db = sqlite3.connect(folder / whatsapp.DATABASE, isolation_level=None)
    db.execute("DELETE FROM ZWAPROFILEPUSHNAME")
    db.close()
    doc = _doc(_run(tmp_path, "whatsapp.read", chat=2))
    assert {m["id"]: m["sender"] for m in doc["messages"]} == {20: "Dana", 21: None}
    assert ENCODED_PUSH not in json.dumps(doc)


def test_search_narrows_by_chat_and_dates(folder: Path, tmp_path: Path) -> None:
    assert [
        m["id"] for m in _doc(_run(tmp_path, "whatsapp.search", query="dinner", chat=1))["messages"]
    ] == [11, 10]
    since = _doc(_run(tmp_path, "whatsapp.search", query="dinner", since="2026-11-20"))
    assert [m["id"] for m in since["messages"]] == [20]
    before = _doc(_run(tmp_path, "whatsapp.search", query="dinner", before="2026-11-20"))
    assert [m["id"] for m in before["messages"]] == [11, 10]


def test_search_treats_its_words_literally(folder: Path, tmp_path: Path) -> None:
    assert _doc(_run(tmp_path, "whatsapp.search", query="%"))["total"] == 0
    assert _doc(_run(tmp_path, "whatsapp.search", query="_"))["total"] == 0


def test_read_gives_the_latest_messages_oldest_first_and_pages_back(
    folder: Path, tmp_path: Path
) -> None:
    doc = _doc(_run(tmp_path, "whatsapp.read", chat=1, limit=2))
    assert doc["chat"] == {"id": 1, "name": "Alice", "kind": "direct"}
    assert [m["id"] for m in doc["messages"]] == [11, 12] and doc["more_before"] is True
    # A photo comes with its kind and no content, not even its caption.
    assert doc["messages"][1] == {
        "id": 12,
        "date": "2026-11-20T00:01:00Z",
        "from_me": False,
        "kind": "image",
    }
    older = _doc(_run(tmp_path, "whatsapp.read", chat=1, before_id=11))
    assert [m["id"] for m in older["messages"]] == [10] and older["more_before"] is False


def test_read_refuses_an_unknown_chat_a_status_chat_or_a_message_of_another_chat(
    folder: Path, tmp_path: Path
) -> None:
    for args in ({"chat": 99}, {"chat": 3}, {"chat": 1, "before_id": 20}):
        reply = _run(tmp_path, "whatsapp.read", **args)
        assert reply.code == whatsapp.REFUSED and reply.stdout == b""
        assert reply.stderr.startswith(b"lucille-host whatsapp: no such")


def test_no_reply_carries_a_whatsapp_id_or_phone_number(folder: Path, tmp_path: Path) -> None:
    replies = [
        _run(tmp_path, "whatsapp.chats"),
        _run(tmp_path, "whatsapp.search", query="a"),
        _run(tmp_path, "whatsapp.read", chat=1),
        _run(tmp_path, "whatsapp.read", chat=2),
    ]
    for reply in replies:
        for jid in (ALICE_JID, GROUP_JID, MEMBER_JID, MEMBER2_JID):
            assert jid.split("@")[0].encode() not in reply.stdout


def test_messages_still_in_the_log_are_read(folder: Path, tmp_path: Path) -> None:
    assert (folder / (whatsapp.DATABASE + "-wal")).stat().st_size > 0
    # Nothing was folded into the database file: without the log it would hold no table.
    bare = sqlite3.connect(f"file:{folder / whatsapp.DATABASE}?mode=ro&immutable=1", uri=True)
    assert bare.execute("SELECT count(*) FROM sqlite_master").fetchone() == (0,)
    bare.close()
    assert _doc(_run(tmp_path, "whatsapp.chats"))["total"] == 2


# --- the app's files are never touched --------------------------------------------------------


def test_the_apps_files_are_left_exactly_as_they_were(folder: Path, tmp_path: Path) -> None:
    before = _hashes(folder)
    for operation, args in (
        ("whatsapp.chats", {}),
        ("whatsapp.search", {"query": "dinner"}),
        ("whatsapp.read", {"chat": 2}),
    ):
        _doc(_run(tmp_path, operation, **args))
    assert _hashes(folder) == before


def test_the_private_copy_is_removed_after_every_reply(folder: Path, tmp_path: Path) -> None:
    _doc(_run(tmp_path, "whatsapp.chats"))
    assert _left_in(tmp_path) == []
    _run(tmp_path, "whatsapp.read", chat=99)
    assert _left_in(tmp_path) == []
    # It is the host's own folder, never /tmp, and closed to everyone else.
    assert ((_state(tmp_path) / whatsapp.SCRATCH).stat().st_mode & 0o777) == 0o700
    assert whatsapp.SCRATCH == ops.WHATSAPP_SCRATCH
    assert all(ops.OPERATIONS[n].scratch == whatsapp.SCRATCH for n in whatsapp.OPERATIONS)


def test_what_a_killed_child_left_is_removed_when_the_next_one_starts(
    folder: Path, tmp_path: Path
) -> None:
    """A child killed on its timeout or by `kill` never reaches its own clean-up (review of #141):
    the next child removes what it left, whatever the host did."""
    old = _state(tmp_path) / whatsapp.SCRATCH / "tmpkilled"
    old.mkdir(parents=True)
    (old / "c.sqlite").write_bytes(b"a copy of every message")
    (old / "c.sqlite-wal").write_bytes(b"and its log")
    _doc(_run(tmp_path, "whatsapp.chats"))
    assert _left_in(tmp_path) == []


def test_a_link_in_the_copy_folders_place_is_refused_and_not_followed(
    folder: Path, tmp_path: Path
) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep").write_text("kept")
    (_state(tmp_path) / whatsapp.SCRATCH).symlink_to(elsewhere, target_is_directory=True)
    reply = _run(tmp_path, "whatsapp.chats")
    assert reply == whatsapp.Reply(whatsapp.INTERNAL, b"", (whatsapp.INTERNAL_LINE + "\n").encode())
    assert (elsewhere / "keep").read_text() == "kept"


def test_a_database_that_keeps_changing_is_copied_again_then_refused(
    folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copied = whatsapp._copy
    calls = []

    def moving(fd: int, dest: str) -> None:
        copied(fd, dest)
        calls.append(dest)
        with open(folder / whatsapp.DATABASE, "ab") as handle:
            handle.write(b"\0")

    monkeypatch.setattr(whatsapp, "_copy", moving)
    reply = _run(tmp_path, "whatsapp.chats")
    assert reply.code == whatsapp.CAP and reply.stdout == b""
    assert b"kept writing" in reply.stderr
    assert len(calls) == 2 * whatsapp.COPY_TRIES


def test_a_copy_that_changed_once_is_taken_again(
    folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copied = whatsapp._copy
    calls = []

    def once(fd: int, dest: str) -> None:
        copied(fd, dest)
        calls.append(dest)
        if len(calls) == 1:
            os.utime(folder / whatsapp.DATABASE, ns=(1, 1))

    monkeypatch.setattr(whatsapp, "_copy", once)
    assert _doc(_run(tmp_path, "whatsapp.chats"))["total"] == 2
    assert len(calls) == 4


# --- what it refuses --------------------------------------------------------------------------


def test_no_database_is_exit_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    reply = _run(tmp_path, "whatsapp.chats")
    assert reply.code == whatsapp.ABSENT and reply.stdout == b""
    assert (
        reply.stderr
        == b"lucille-host whatsapp: no ChatStorage.sqlite in this folder, or it is not a file\n"
    )


def test_a_link_or_a_folder_in_the_databases_place_is_refused(
    folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    linked = tmp_path / "linked"
    linked.mkdir()
    (linked / whatsapp.DATABASE).symlink_to(folder / whatsapp.DATABASE)
    monkeypatch.chdir(linked)
    assert _run(tmp_path, "whatsapp.chats").code == whatsapp.ABSENT
    shaped = tmp_path / "shaped"
    (shaped / whatsapp.DATABASE).mkdir(parents=True)
    monkeypatch.chdir(shaped)
    assert _run(tmp_path, "whatsapp.chats").code == whatsapp.ABSENT


def test_a_link_in_the_logs_place_is_refused(
    folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "other"
    other.mkdir()
    (other / whatsapp.DATABASE).write_bytes((folder / whatsapp.DATABASE).read_bytes())
    (other / (whatsapp.DATABASE + "-wal")).symlink_to(folder / (whatsapp.DATABASE + "-wal"))
    monkeypatch.chdir(other)
    assert _run(tmp_path, "whatsapp.chats").code == whatsapp.ABSENT


def test_a_database_in_another_form_is_exit_3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, build in (
        ("renamed", "CREATE TABLE ZWACHATSESSION (Z_PK INTEGER PRIMARY KEY, ZNAME VARCHAR);"),
        ("other", "CREATE TABLE notes (id INTEGER);"),
    ):
        root = tmp_path / name
        root.mkdir()
        db = sqlite3.connect(root / whatsapp.DATABASE)
        db.executescript(build)
        db.close()
        monkeypatch.chdir(root)
        reply = _run(tmp_path, "whatsapp.chats")
        assert reply.code == whatsapp.REFUSED and reply.stdout == b""
        assert b"form this release does not read" in reply.stderr
    root = tmp_path / "text"
    root.mkdir()
    (root / whatsapp.DATABASE).write_text("not a database")
    monkeypatch.chdir(root)
    assert _run(tmp_path, "whatsapp.chats").code == whatsapp.REFUSED


def test_a_database_without_the_optional_columns_still_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "lean"
    root.mkdir()
    db = sqlite3.connect(root / whatsapp.DATABASE)
    db.executescript(
        "CREATE TABLE ZWACHATSESSION (Z_PK INTEGER PRIMARY KEY, ZCONTACTJID VARCHAR, "
        "ZPARTNERNAME VARCHAR, ZLASTMESSAGEDATE TIMESTAMP, ZSESSIONTYPE INTEGER);"
        "CREATE TABLE ZWAMESSAGE (Z_PK INTEGER PRIMARY KEY, ZCHATSESSION INTEGER, "
        "ZISFROMME INTEGER, ZMESSAGEDATE TIMESTAMP, ZTEXT VARCHAR);"
        "INSERT INTO ZWACHATSESSION VALUES (1, 'x@g.us', 'Group', 0, 1);"
        "INSERT INTO ZWAMESSAGE VALUES (5, 1, 0, 0, 'hello');"
    )
    db.close()
    monkeypatch.chdir(root)
    chats = _doc(_run(tmp_path, "whatsapp.chats"))["chats"]
    assert chats == [
        {"id": 1, "name": "Group", "kind": "group", "last_message_at": "2001-01-01T00:00:00Z"}
    ]
    message = _doc(_run(tmp_path, "whatsapp.read", chat=1))["messages"][0]
    assert message == {
        "id": 5,
        "date": "2001-01-01T00:00:00Z",
        "from_me": False,
        "sender": None,
        "kind": "text",
        "text": "hello",
    }


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--", "whatsapp.chats"],
        ["--", "whatsapp.send", "{}"],
        ["--", "whatsapp.chats", "{}"],
        ["--", "whatsapp.chats", '{"root": "chats", "extra": 1}'],
        ["--", "whatsapp.search", '{"root": "chats", "query": "a\\u0007b"}'],
        ["--", "whatsapp.search", '{"root": "chats", "query": "a", "since": "2026-02-30"}'],
        ["--", "whatsapp.read", '{"root": "chats", "chat": 0}'],
        ["x", "whatsapp.chats", '{"root": "chats"}'],
        ["--", "whatsapp.chats", "[" * 200 + "]" * 200],
    ],
)
def test_malformed_arguments_are_internal(argv: list[str], folder: Path, tmp_path: Path) -> None:
    state = ["--state", str(_state(tmp_path))]
    reply = whatsapp.main([*state, *argv] if argv[:1] == ["--"] else argv)
    assert reply == whatsapp.Reply(whatsapp.INTERNAL, b"", (whatsapp.INTERNAL_LINE + "\n").encode())


# --- what it writes ---------------------------------------------------------------------------


def test_a_private_key_in_a_message_is_redacted_within_that_message(
    folder: Path, tmp_path: Path
) -> None:
    db = sqlite3.connect(folder / whatsapp.DATABASE, isolation_level=None)
    db.execute(
        "INSERT INTO ZWAMESSAGE VALUES (40, 1, 0, ?, ?, 0, NULL, NULL, NULL, NULL)",
        (_apple("2026-11-23"), "key: " + SECRET_BLOCK),
    )
    db.close()
    doc = _doc(_run(tmp_path, "whatsapp.read", chat=1, limit=1))
    message = doc["messages"][0]
    assert "BEGIN PRIVATE KEY" not in json.dumps(doc) and "MIIEvQ" not in json.dumps(doc)
    assert message["text"].endswith(_output.PRIVATE_KEY_MARK)
    assert message["text_truncated"] is True


def test_long_text_is_cut_and_the_document_fits_the_stream(folder: Path, tmp_path: Path) -> None:
    db = sqlite3.connect(folder / whatsapp.DATABASE, isolation_level=None)
    db.executemany(
        "INSERT INTO ZWAMESSAGE VALUES (?, 2, 0, ?, ?, 0, NULL, NULL, NULL, NULL)",
        [(100 + i, _apple("2026-11-24", i), '"' * 9000) for i in range(60)],
    )
    db.close()
    reply = _run(tmp_path, "whatsapp.read", chat=2, limit=200)
    doc = _doc(reply)
    assert envelope.size(reply.stdout.decode()) <= whatsapp.DOCUMENT_CAP
    assert doc["truncated"] is True and doc["more_before"] is True
    newest = doc["messages"][-1]
    assert newest["id"] == 159 and newest["text_truncated"] is True
    assert len(newest["text"].encode()) == whatsapp.TEXT_CAP
    search = _run(tmp_path, "whatsapp.search", query='"', limit=50)
    assert envelope.size(search.stdout.decode()) <= whatsapp.DOCUMENT_CAP
    assert _doc(search)["messages"][0]["id"] == 159


def test_args_the_catalog_accepts_are_the_ones_the_child_reads() -> None:
    for name in whatsapp.OPERATIONS:
        assert ops.OPERATIONS[name].walks_root
    assert set(ops.OPERATIONS["whatsapp.read"].params()["properties"]) == {
        "root",
        "chat",
        "before_id",
        "limit",
    }


# --- as a process -----------------------------------------------------------------------------


def _child(cwd: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    command = [
        sys.executable,
        "-I",
        "-B",
        "-W",
        "ignore",
        "-X",
        "utf8",
        "-m",
        "lucille_host.whatsapp",
    ]
    env = {"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"}
    return subprocess.run(
        [*command, *args], cwd=cwd, env=env, capture_output=True, check=False, timeout=60
    )


def test_the_child_writes_one_document_and_exits_0(folder: Path) -> None:
    state = str(_state(folder.parent))
    done = _child(folder, "--state", state, "--", "whatsapp.chats", json.dumps({"root": "chats"}))
    assert done.returncode == 0 and done.stderr == b""
    assert json.loads(done.stdout)["total"] == 2


def test_the_child_exits_with_its_line_and_nothing_on_standard_output(tmp_path: Path) -> None:
    state = str(_state(tmp_path))
    done = _child(tmp_path, "--state", state, "--", "whatsapp.chats", json.dumps({"root": "chats"}))
    assert done.returncode == whatsapp.ABSENT and done.stdout == b""
    assert done.stderr.startswith(b"lucille-host whatsapp: no ChatStorage.sqlite")


# --- review fixes (#141) ----------------------------------------------------------------------


def test_a_search_never_matches_what_it_would_not_show(folder: Path, tmp_path: Path) -> None:
    """A photo's caption matched would tell Lucille what it says through the match alone, so a
    search looks only in the kinds whose text it returns (review of #141)."""
    doc = _doc(_run(tmp_path, "whatsapp.search", query="photo caption"))
    assert (doc["total"], doc["messages"]) == (0, [])


def test_paging_back_reaches_every_message_of_a_chat_undated_ones_included(
    folder: Path, tmp_path: Path
) -> None:
    db = sqlite3.connect(folder / whatsapp.DATABASE, isolation_level=None)
    db.executemany(
        "INSERT INTO ZWAMESSAGE VALUES (?, 1, 0, NULL, ?, 0, NULL, NULL, NULL, NULL)",
        [(50, "no date one"), (51, "no date two")],
    )
    db.close()
    seen: list[int] = []
    page = _doc(_run(tmp_path, "whatsapp.read", chat=1, limit=1))
    seen += [m["id"] for m in page["messages"]]
    while page["more_before"]:
        page = _doc(_run(tmp_path, "whatsapp.read", chat=1, limit=1, before_id=seen[-1]))
        seen += [m["id"] for m in page["messages"]]
    assert seen == [12, 11, 10, 51, 50]
    # The undated ones come oldest, in the same order a single read gives.
    whole = _doc(_run(tmp_path, "whatsapp.read", chat=1, limit=200))
    assert [m["id"] for m in whole["messages"]] == [50, 51, 10, 11, 12]
    assert whole["messages"][0]["date"] is None


def test_the_host_empties_the_copy_folder_after_a_child_it_killed(
    folder: Path, tmp_path: Path, make_context: Any, state_dir: Path
) -> None:
    """The child is killed on its timeout before its own clean-up can run (review of #141,
    reproduced with SIGKILL); whatever it copied is gone once the host's execute returns."""
    from lucille_host.jobs import Job, Ready, check, execute

    ctx = make_context(enabled=["whatsapp.chats"], roots={"chats": folder})
    ready = check(Job(job_id=JOB_ID, op="whatsapp.chats", args={"root": "chats"}), ctx)
    assert isinstance(ready, Ready)
    copy = state_dir / whatsapp.SCRATCH / "tmpcopy"
    writer = (
        "import os, time\n"
        f"os.makedirs({str(copy)!r})\n"
        f"open(os.path.join({str(copy)!r}, 'c.sqlite'), 'w').write('every message')\n"
        "time.sleep(60)\n"
    )
    ready = dataclasses.replace(ready, argv=(sys.executable, "-c", writer), timeout_s=2)
    outcome = execute(ready, ctx)
    assert (outcome.status, outcome.code) == ("failed", "timeout")
    assert not (state_dir / whatsapp.SCRATCH).exists()


def test_run_empties_a_copy_a_host_that_stopped_abruptly_left(
    folder: Path, tmp_path: Path, state_dir: Path
) -> None:
    """The host and its child both died (power lost, or both SIGKILLed): neither emptied the copy
    folder. `run` empties it once it holds the run lock, when no child can be running (review
    of #141)."""
    from lucille_host import loop

    left = state_dir / whatsapp.SCRATCH / "tmpstopped"
    left.mkdir(parents=True)
    (left / "c.sqlite").write_bytes(b"every message")
    with loop.one_run(state_dir):
        assert not (state_dir / whatsapp.SCRATCH).exists()
