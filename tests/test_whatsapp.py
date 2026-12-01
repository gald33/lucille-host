"""The WhatsApp operations' child (``src/lucille_host/whatsapp.py``).

Every test builds a stand-in for the Mac app's ``ChatStorage.sqlite`` in a temporary folder: the
tables and columns the child reads, in WAL mode as the app keeps it, with made-up chats. Each runs
the child's ``main`` in that folder, or runs the child as a real process there. No test reads a
real WhatsApp database.
"""

from __future__ import annotations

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
SECRET_BLOCK = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n"


def _apple(day: str, seconds: int = 0) -> float:
    return whatsapp._apple(day) + seconds


SCHEMA = """
CREATE TABLE ZWACHATSESSION (
    Z_PK INTEGER PRIMARY KEY, ZCONTACTJID VARCHAR, ZPARTNERNAME VARCHAR,
    ZLASTMESSAGEDATE TIMESTAMP, ZSESSIONTYPE INTEGER, ZUNREADCOUNT INTEGER, ZARCHIVED INTEGER
);
CREATE TABLE ZWAGROUPMEMBER (Z_PK INTEGER PRIMARY KEY, ZMEMBERJID VARCHAR, ZCONTACTNAME VARCHAR);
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
            (21, 2, 0, _apple("2026-11-22"), "Meet at 7", 0, None, "Ron", GROUP_JID, None),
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


def _copies(tmp_path: Path) -> Any:
    def make() -> str:
        made = tmp_path / f"copy-{len(list(tmp_path.glob('copy-*')))}"
        made.mkdir(mode=0o700)
        return str(made)

    return make


def _run(tmp_path: Path, operation: str, **args: Any) -> whatsapp.Reply:
    return whatsapp.main(
        ["--", operation, json.dumps({"root": "chats", **args})], temporary=_copies(tmp_path)
    )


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
        for jid in (ALICE_JID, GROUP_JID, MEMBER_JID):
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
    _run(tmp_path, "whatsapp.read", chat=99)
    assert [p for p in tmp_path.glob("copy-*")] == []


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
def test_malformed_arguments_are_internal(argv: list[str], folder: Path) -> None:
    reply = whatsapp.main(argv)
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
    done = _child(folder, "--", "whatsapp.chats", json.dumps({"root": "chats"}))
    assert done.returncode == 0 and done.stderr == b""
    assert json.loads(done.stdout)["total"] == 2


def test_the_child_exits_with_its_line_and_nothing_on_standard_output(tmp_path: Path) -> None:
    done = _child(tmp_path, "--", "whatsapp.chats", json.dumps({"root": "chats"}))
    assert done.returncode == whatsapp.ABSENT and done.stdout == b""
    assert done.stderr.startswith(b"lucille-host whatsapp: no ChatStorage.sqlite")
