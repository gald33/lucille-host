"""The v0.1 catalog: its entries, and that each entry's parameter schema is the spec's."""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from types import MappingProxyType
from typing import Any

import jsonschema
import pytest

from lucille_host import _exec, spec
from lucille_host.jobs import Context, Job, Ready, check
from lucille_host.ops import (
    CATALOG_VERSION,
    HOST_FILLED,
    HOST_PROFILE,
    HOST_PYTHON,
    HOST_STATE,
    MAX_TIMEOUT_S,
    OPERATIONS,
    Operation,
    args_valid,
    catalog_version,
)
from tests._host import MakeContext
from tools.guards import macos_lint

REPO_ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = re.compile(r"\{[a-z_][a-z0-9_]*\}")
CHOICE = re.compile(r"\{([a-z_][a-z0-9_]*)\?--[a-z][a-z0-9-]*:--[a-z][a-z0-9-]*\}")


def _resolved(value: Any, defs: dict[str, Any]) -> Any:
    """``value`` with every ``$ref`` into ``#/$defs/`` replaced and every description dropped."""
    if isinstance(value, dict):
        if "$ref" in value:
            target = defs[value["$ref"].removeprefix("#/$defs/")]
            merged = {**target, **{k: v for k, v in value.items() if k != "$ref"}}
            return _resolved(merged, defs)
        return {k: _resolved(v, defs) for k, v in value.items() if k != "description"}
    if isinstance(value, list):
        return [_resolved(v, defs) for v in value]
    return value


def _spec_args(op: str) -> dict[str, Any]:
    schema = spec.load_schema("request")
    return _resolved(schema["$defs"][f"args.{op}"], schema["$defs"])


def test_catalog_entries() -> None:
    assert set(OPERATIONS) == {
        "host.describe",
        "host.sleep",
        "files.sha256",
        "files.search",
        "github.read",
        "gmail.check",
        "gmail.mailboxes",
        "gmail.search",
        "gmail.read",
        "credential.ask",
        "whatsapp.chats",
        "whatsapp.search",
        "whatsapp.read",
        "shell.run",
        "browser.open",
        "browser.read",
        "browser.act",
        "browser.screenshot",
    }
    with pytest.raises(TypeError):
        OPERATIONS["host.shell"] = OPERATIONS["host.describe"]  # type: ignore[index]

    describe = OPERATIONS["host.describe"]
    assert describe.argv is None and not describe.runs_child
    assert describe.default_enabled

    sleep = OPERATIONS["host.sleep"]
    assert not sleep.default_enabled
    assert dict(sleep.argv or {}) == {
        "linux": ("/bin/sleep", "{n}"),
        "macos": ("/bin/sleep", "{n}"),
    }
    assert sleep.build_argv("linux", {"n": 7}) == ("/bin/sleep", "7")
    assert sleep.timeout({"n": 1}) == 31
    assert sleep.timeout({"n": 240}) == 270

    sha = OPERATIONS["files.sha256"]
    assert not sha.default_enabled
    assert dict(sha.argv or {}) == {
        "linux": ("/usr/bin/sha256sum", "--", "{path}"),
        "macos": ("/usr/bin/shasum", "-a", "256", "--", "{path}"),
    }
    assert sha.timeout({"root": "docs", "path": "a"}) == 30
    hostile = "a b; rm -rf ~ $(id) `id`"
    assert sha.build_argv("linux", {"root": "docs", "path": hostile}) == (
        "/usr/bin/sha256sum",
        "--",
        hostile,
    )

    github = OPERATIONS["github.read"]
    assert not github.default_enabled and github.runs_host_python
    proxy_argv = (
        HOST_PYTHON,
        *("-I", "-B", "-W", "ignore", "-X", "utf8", "-m", "lucille_host.proxy"),
        *("--state", HOST_STATE, "--profile", HOST_PROFILE, "--", "{credential}", "{path}"),
    )
    assert dict(github.argv or {}) == {"linux": proxy_argv, "macos": proxy_argv}
    assert dict(github.env_copy or {}) == {
        "macos": ("HOME",),
        "linux": ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR"),
    }
    assert github.timeout({"credential": "personal", "path": "/user"}) == 30
    host = {HOST_PYTHON: "/opt/py/bin/python3", HOST_STATE: "/s t", HOST_PROFILE: "work"}
    assert github.build_argv("linux", {"credential": "personal", "path": "/user"}, host) == (
        "/opt/py/bin/python3",
        *("-I", "-B", "-W", "ignore", "-X", "utf8", "-m", "lucille_host.proxy"),
        *("--state", "/s t", "--profile", "work", "--", "personal", "/user"),
    )
    # A value the host fills is never taken from a request, and one it lacks fails the build.
    with pytest.raises(ValueError):
        github.build_argv("linux", {"credential": "personal", "path": "/user"})
    with pytest.raises(ValueError):
        github.build_argv(
            "linux", {"credential": "personal", "path": "/user"}, {HOST_PYTHON: "/py"}
        )

    for op in OPERATIONS.values():
        if op.argv is None:
            continue
        for family, template in op.argv.items():
            assert template[0].startswith("/") or template[0] == HOST_PYTHON, (op.name, family)
            # A host-filled element is never a request's placeholder.
            assert not HOST_FILLED & {e for e in template if PLACEHOLDER.fullmatch(e)}
            properties = op.params()["properties"]
            for index, element in enumerate(template):
                if PLACEHOLDER.fullmatch(element) is None:
                    continue
                kind = properties[element[1:-1]]["type"]
                if kind == "string":
                    # A string from a request always comes after "--".
                    assert "--" in template[:index], (op.name, family, element)
                else:
                    assert kind == "integer" and properties[element[1:-1]]["minimum"] >= 1
            # A boolean picks one of two of the template's own flags, before "--".
            for index, element in enumerate(template):
                choice = CHOICE.fullmatch(element)
                if choice is not None:
                    assert properties[choice.group(1)]["type"] == "boolean"
                    assert "--" in template[index:], (op.name, family, element)

    assert re.fullmatch(r"[0-9a-f]{64}", CATALOG_VERSION)


def test_catalog_params_equal_spec_args() -> None:
    for name, op in OPERATIONS.items():
        assert op.params() == _spec_args(name), name


def test_definition_hash_covers_the_entry() -> None:
    sha = OPERATIONS["files.sha256"]
    changed_argv = dataclasses.replace(
        sha, argv=MappingProxyType({"linux": ("/bin/cat", "--", "{path}"), "macos": ("/bin/cat",)})
    )
    changed_timeout = dataclasses.replace(sha, timeout_s=31)
    hashes = {sha.definition_hash, changed_argv.definition_hash, changed_timeout.definition_hash}
    assert len(hashes) == 3
    # Whether a fresh install enables it does not change what the entry does.
    assert dataclasses.replace(sha, default_enabled=True).definition_hash == sha.definition_hash


def test_definition_hash_covers_operands_schema_limits_and_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An upgrade that changes any part of what an enabled entry does disables it (acceptance 3),
    so each part is in the hash: dropping the './-' rewrite, a schema, the extra time an argument
    buys, the cap on time, or a variable added to the child's environment."""
    sha, sleep = OPERATIONS["files.sha256"], OPERATIONS["host.sleep"]
    other_schema = sha.params_json.replace("1024", "1023")
    assert other_schema != sha.params_json
    for base, changed in (
        (sha, dataclasses.replace(sha, file_operands=())),
        (sha, dataclasses.replace(sha, params_json=other_schema)),
        (sleep, dataclasses.replace(sleep, timeout_plus_arg=None)),
    ):
        assert changed.definition_hash != base.definition_hash, changed
    before = sha.definition_hash
    monkeypatch.setattr("lucille_host.ops.CHILD_ENV", {**_exec.CHILD_ENV, "HOME": "/"})
    assert sha.definition_hash != before
    monkeypatch.undo()
    monkeypatch.setattr("lucille_host.ops.MAX_TIMEOUT_S", 301)
    assert sha.definition_hash != before
    monkeypatch.undo()
    # The names copied from the host's environment, per OS, and which elements the host fills.
    github = OPERATIONS["github.read"]
    template = dict(github.argv or {})
    for changed in (
        dataclasses.replace(github, env_copy=MappingProxyType({"macos": ("HOME",)})),
        dataclasses.replace(
            github,
            env_copy=MappingProxyType(
                {**dict(github.env_copy or {}), "linux": ("XDG_RUNTIME_DIR", "SSL_CERT_FILE")}
            ),
        ),
        dataclasses.replace(
            github,
            argv=MappingProxyType(
                {f: tuple("/s" if e == HOST_STATE else e for e in t) for f, t in template.items()}
            ),
        ),
        dataclasses.replace(
            github,
            argv=MappingProxyType({f: ("/usr/bin/python3", *t[1:]) for f, t in template.items()}),
        ),
    ):
        assert changed.definition_hash != github.definition_hash, changed


# This release's hashes, from before the catalog carried words for shells: adding the words changed
# none of them, so no install's enabled entry turned off.
# github.read was added later, with a field the others do not write (env_copy): adding the field
# changed none of the three hashes before it.
HASHES = {
    "host.describe": "734b854a4e4e0fb7128dc9cce6147de7e7386c20a92b44cf77086031240cc0c4",
    "host.sleep": "868830c4433044a8d4cb3e3a39ab7985d44a6cce394362a23ae7fcfaa79a5e8d",
    "files.sha256": "1c29598400572d7e1f93e5cc3ee6df17edfad5be1a78c7e33432a2704bfdddea",
    "files.search": "21a5d4e7eb4919ec3c4dedbdbb8efe152ebccc5716cfd4d613ebee4a7ff772d9",
    "github.read": "7f32ad23f86007c7a605027655ff2edd341b2395e9a9554ba08cddaedff60906",
    "gmail.check": "ec32dd5a84cdb7e9049d53f9d45856f91ad485f035e730891c6c31f0b4262d3f",
    "gmail.mailboxes": "6e83854a220198786480f5351698afeb31772b063b85d6d36ec27a869a652c7a",
    "gmail.search": "23ddbfe59aa0647a5700b2c50999c23934e71e0b851c6997519743ce475aeca1",
    "gmail.read": "edfd1db766b04b134996e29935f3d480eca2931aaadc7119c854ad9a7c71c556",
    "credential.ask": "dc0b914b618fcdfe780bc562de97da7188a15050597b2dee3a3244352105b108",
    "whatsapp.chats": "6d884aa6f1dfb44029c7566390db93a3777ffe503e4ca6a5e94cf08ed3ab2b6d",
    "whatsapp.search": "8383da84e11153197ffb8afe051911d74f4557c46d1b896e9b727dfcda720877",
    "whatsapp.read": "97936988b22b2c5aab0c6b55a9e9649ab68f15413852260685faa3a582faf787",
    "shell.run": "a4c7760f3d38494a1ab1d725a62f60b4b8e6daffc9796a36df5c80e4d0e30060",
    "browser.open": "ae5c5269b857849d8e3c1c21f6cc725057ad2e25bd43e3765dc0f09f17ba3b31",
    "browser.read": "aa5ba92574309e9726c4c87d14ab8b404c0e02ee5ade3faa20b16ef756c81291",
    "browser.act": "bb450b33e17abadc3386679eac6c051d4b4db7b20251af39f9e1650d533f162a",
    "browser.screenshot": "2b209a80ab091a7e5b276f7375c30608225c735b1ea6b98290c49df80b2bac8f",
}
VERSION_BEFORE_WORDS = "06fe2f327b0916227970e377eaad94b064a7631bd7ff2696b3cef675bd607f35"
VERSION_WITH_GITHUB_READ = "49f81c2d24e04c15a0b38268434523da60ee4cb5bbb8283c8f4f725e15711652"
VERSION_WITH_GMAIL = "dc430cc7c08f0f36be46233c2d807ddb7ec7de07746ddb990e3247a950ca2bd0"
VERSION_WITH_FILES_SEARCH = "fbb41771c2e57bd99a0873ac65bf852a3bff6d529efa9636ae4d5a9b330e97bc"
VERSION_WITH_ASK = "ffda8ab1c65ac3fe446d714994d43456b40baa37f3c1d87c64a33bdc6d5d255a"
VERSION_WITH_WHATSAPP = "1221a152bfefb79852addb6fa594ab9afe2b957736e2bd86c6754247cf6d878c"
VERSION_WITH_SHELL = "149abf35970801fae1c80cf3de865d8fb1f051ca6cc7129ba35b9c38aecddd11"
VERSION_WITH_BROWSER = "ad0ce5fe539d882d229ca1d7afbd7c5f5da76bdfd3d7c3c49eb24e8e496fe5fd"


def _with_about(op: Operation, **changes: Any) -> Operation:
    return dataclasses.replace(op, about=dataclasses.replace(op.about, **changes))


def test_copy_fields_outside_definition_hash() -> None:
    assert {name: op.definition_hash for name, op in OPERATIONS.items()} == HASHES
    assert CATALOG_VERSION == VERSION_WITH_BROWSER
    assert CATALOG_VERSION == catalog_version(tuple(OPERATIONS.values()))
    before_browser = tuple(op for op in OPERATIONS.values() if not op.name.startswith("browser."))
    assert catalog_version(before_browser) == VERSION_WITH_SHELL
    before_shell = tuple(op for op in before_browser if op.name != "shell.run")
    assert catalog_version(before_shell) == VERSION_WITH_WHATSAPP
    before_whatsapp = tuple(op for op in before_shell if not op.name.startswith("whatsapp."))
    assert catalog_version(before_whatsapp) == VERSION_WITH_ASK
    before_ask = tuple(op for op in before_whatsapp if op.name != "credential.ask")
    assert catalog_version(before_ask) == VERSION_WITH_FILES_SEARCH
    before_search = tuple(op for op in before_ask if op.name != "files.search")
    assert catalog_version(before_search) == VERSION_WITH_GMAIL
    before_gmail = tuple(op for op in before_search if not op.name.startswith("gmail."))
    assert catalog_version(before_gmail) == VERSION_WITH_GITHUB_READ
    first_three = tuple(op for op in before_gmail if op.name != "github.read")
    assert catalog_version(first_three) == VERSION_BEFORE_WORDS
    # summary, sends and diagnostic describe an entry and decide nothing: changing them leaves
    # every hash, and the catalog version, as they are.
    reworded = []
    for op in OPERATIONS.values():
        for changes in (
            {"summary": "Other words"},
            {"sends": "Lucille gets other words."},
            {"diagnostic": not op.about.diagnostic},
        ):
            assert _with_about(op, **changes).definition_hash == op.definition_hash, changes
        reworded.append(
            _with_about(op, summary="Other words", sends="Other words.", diagnostic=True)
        )
    assert catalog_version(tuple(reworded)) == CATALOG_VERSION
    # sends_file_content is what a shell's consent rests on, so it is part of the definition when
    # it is true: a release that makes an entry send file contents turns it off until enabled
    # again. False is not written, which is why the hashes above did not change.
    sha = OPERATIONS["files.sha256"]
    assert "sends_file_content" not in sha._definition()
    flipped = _with_about(sha, sends_file_content=True)
    assert flipped.definition_hash != sha.definition_hash
    others = tuple(op for op in OPERATIONS.values() if op.name != sha.name)
    assert catalog_version((*others, flipped)) != CATALOG_VERSION
    # files.search sends lines of files, so its definition says so.
    search = OPERATIONS["files.search"]
    assert search._definition()["sends_file_content"] is True
    assert _with_about(search, sends_file_content=False).definition_hash != search.definition_hash
    # What decides what the entry does is still in it.
    assert dataclasses.replace(sha, timeout_s=31).definition_hash != sha.definition_hash


def _must_never_claim() -> list[str]:
    # One reading of PRIVACY.md's list, the Mac lint's: a phrase the file wraps across lines is
    # one phrase, and fewer than 15 phrases fails.
    text = (REPO_ROOT / "PRIVACY.md").read_text(encoding="utf-8")
    return macos_lint.must_not_claim_phrases(text)


def test_catalog_copy_must_not_claim() -> None:
    phrases = _must_never_claim()
    for name, op in OPERATIONS.items():
        for words in (op.about.summary, op.about.sends):
            assert macos_lint.claims(words, phrases) == [], (name, words)
        assert 0 < len(op.about.summary) <= 60 and 0 < len(op.about.sends) <= 300
        assert op.about.summary.isascii() and op.about.sends.isascii()
    sha = OPERATIONS["files.sha256"].about
    assert sha.summary == "Check a file's fingerprint"
    assert sha.sends == (
        "Lucille gets a code that identifies the file's exact contents, not the contents."
    )
    # host.sleep is the one diagnostic entry. files.search sends file contents, and so do the
    # WhatsApp entries, which read the Mac app's database file in a folder the user chose.
    assert [n for n, op in OPERATIONS.items() if op.about.diagnostic] == ["host.sleep"]
    assert [n for n, op in OPERATIONS.items() if op.about.sends_file_content] == [
        "files.search",
        "whatsapp.chats",
        "whatsapp.search",
        "whatsapp.read",
        "shell.run",
    ]


def test_the_spec_and_the_catalog_say_the_same_words() -> None:
    # spec/CLI.md section 8 lists each entry's words, as the catalog holds them.
    text = (REPO_ROOT / "spec" / "CLI.md").read_text(encoding="utf-8")
    for name, op in OPERATIONS.items():
        about = op.about
        row = (
            f"| `{name}` | {about.summary} | {about.sends} | "
            f"{str(about.sends_file_content).lower()} | {str(about.diagnostic).lower()} |"
        )
        assert row in text, row


def test_no_time_limit_passes_300_s() -> None:
    assert MAX_TIMEOUT_S == 300
    longer = dataclasses.replace(OPERATIONS["host.sleep"], timeout_s=100)
    assert longer.timeout({"n": 240}) == 300 and longer.timeout({"n": 100}) == 200


def test_an_executable_without_an_execute_bit_is_not_available(tmp_path: Path) -> None:
    program = tmp_path / "program"
    program.write_bytes(Path("/bin/sleep").read_bytes())
    template = (str(program), "{n}")
    entry = dataclasses.replace(
        OPERATIONS["host.sleep"], argv=MappingProxyType({"linux": template, "macos": template})
    )
    program.chmod(0o644)
    assert not entry.available("linux") and not entry.available("macos")
    program.chmod(0o755)
    assert entry.available("linux") and entry.available("macos")


ARG_SAMPLES: dict[str, list[Any]] = {
    "host.describe": [{}, {"x": 1}, [], None],
    "host.sleep": [{"n": 1}, {"n": 240}, {"n": 0}, {"n": 241}, {"n": "5"}, {}, {"n": 5, "m": 1}],
    "files.sha256": [
        {"root": "docs", "path": "a.txt"},
        {"root": "a" * 32, "path": "x" * 1024},
        {"root": "a" * 33, "path": "x"},
        {"root": "docs", "path": "x" * 1025},
        {"root": "Docs", "path": "x"},
        {"root": "9docs", "path": "x"},
        {"root": "my-docs_2", "path": "\U0001f600" * 1024},
        {"root": "docs", "path": ""},
        {"root": "docs"},
        {"root": "docs", "path": "x", "cwd": "/"},
        {"root": "docs", "path": 5},
    ],
}


def test_args_valid_agrees_with_the_spec_schema() -> None:
    for name, samples in ARG_SAMPLES.items():
        schema = _spec_args(name)
        for sample in samples:
            expected = jsonschema.Draft202012Validator(schema).is_valid(sample)
            assert args_valid(OPERATIONS[name], sample) is expected, (name, sample)


def test_args_valid_refuses_what_json_schema_lets_through() -> None:
    # Rule `integers`: a float is not an integer here, though JSON Schema accepts 2.0.
    assert not args_valid(OPERATIONS["host.sleep"], {"n": 2.0})
    # A boolean is never an integer.
    assert not args_valid(OPERATIONS["host.sleep"], {"n": True})
    # '$' in a pattern matches only at the very end, as in ECMA-262. (The jsonschema library uses
    # Python's re, whose '$' also matches before a final newline, so it would accept this.)
    assert not args_valid(OPERATIONS["files.sha256"], {"root": "docs\n", "path": "a"})


SPEC_STEPS_HERE = {"paused", "unknown_op", "not_enabled", "bad_args", "path_outside_root"}
# Operations the spec has and this release's catalog does not yet.
SPEC_ONLY: frozenset[str] = frozenset()


def _fixture_context(
    host_state: dict[str, Any], tmp_path: Path, make_context: MakeContext
) -> Context:
    outside = tmp_path / "outside"
    outside.mkdir()
    roots: dict[str, Path] = {}
    for alias in host_state["roots"]:
        folder = tmp_path / "roots" / alias
        folder.mkdir(parents=True)
        roots[alias] = folder
    for linked in host_state["resolves_outside_root"]:
        first = linked.split("/")[0]
        (roots[host_state["roots"][0]] / first).symlink_to(outside, target_is_directory=True)
    ctx = make_context(
        enabled=[op for op in host_state["enabled_ops"] if op in OPERATIONS],
        roots=roots,
    )
    if host_state["paused"]:
        ctx.controls.pause()
    return ctx


def _decided_here(fixture: dict[str, Any]) -> bool:
    """Whether this release decides the fixture alone: its expected refusal is one of steps 5 to
    9, or it runs, and its operation is not one the spec has but this catalog does not yet."""
    expect = fixture["expect"]["reply"]
    body = fixture["body"]
    if expect is None or not isinstance(body, dict) or body.get("op") in SPEC_ONLY:
        return False
    return expect["status"] in ("done", "failed") or expect.get("code") in SPEC_STEPS_HERE


DECIDED_HERE = [p for p in spec.fixture_paths("request") if _decided_here(spec.load_fixture(p))]


def test_the_fixtures_decided_here_cover_steps_5_to_9() -> None:
    codes = {spec.load_fixture(p)["expect"]["reply"].get("code") for p in DECIDED_HERE}
    assert SPEC_STEPS_HERE <= codes


_AVAILABLE = Operation.available


def _available_here(op: Operation, os_family: str, interpreter: str | None = None) -> bool:
    # The hosted-only entries are available only in a sandbox, not what these decisions are on: the
    # fixtures that name it say, by their host state, whether the host modelled is in one.
    return op.hosted_only or op.name == "files.search" or _AVAILABLE(op, os_family, interpreter)


@pytest.mark.parametrize("path", DECIDED_HERE, ids=lambda p: p.stem)
def test_steps_5_to_9_hold_to_the_request_fixtures(
    path: Path, tmp_path: Path, make_context: MakeContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fixtures this release decides alone. The others are the read loop's (steps 1 to 4,
    dedupe and the messages the host does not answer) or those of an operation in SPEC_ONLY."""
    fixture = spec.load_fixture(path)
    expect = fixture["expect"]["reply"]
    body = fixture["body"]
    # These are the decisions of steps 5 to 9, which hold wherever a catalog program is: a
    # computer without ripgrep at files.search's place (the Mac app's bundled-runtime run of
    # this suite, say) would refuse every files.search not_enabled before them.
    monkeypatch.setattr(Operation, "available", _available_here)
    state = {**spec.default_host_state(), **fixture.get("host_state", {})}
    ctx = _fixture_context(state, tmp_path, make_context)
    job = Job(job_id=body["job_id"], op=body["op"], args=body["args"], caps=body.get("caps"))
    decided = check(job, ctx)
    if expect["status"] in ("done", "failed"):
        assert isinstance(decided, Ready), decided
    else:
        assert decided == expect["code"]
