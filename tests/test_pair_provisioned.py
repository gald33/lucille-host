"""``pair provisioned`` (decisions/0006): a hosted sandbox answers the code its provisioner gave it,
with nobody there to compare the SAS. Outside a sandbox the word means nothing."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from switchboard.testing import hub

from lucille_host import hosted, link, paths, state
from tests._cli import HostCli, collecting
from tests._host import HostEnv

pytestmark = pytest.mark.filterwarnings(
    "ignore:Using `httpx` with `starlette.testclient` is deprecated"
)


@pytest.fixture
def cli(
    host_env: HostEnv,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[HostCli]:
    with hub() as handle:
        host = HostCli(handle, host_env, tmp_path, capsys, monkeypatch)
        yield host
        host.stopping.set()


@pytest.fixture
def sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hosted, "is_hosted", lambda: True)


def _everything_written(cli: HostCli) -> str:
    """The text of every file of the profile but the pair's own store, which holds the pair."""
    dirs = paths.dirs("default")
    found = []
    for folder in {dirs.state, dirs.policy_file.parent}:
        for file in folder.rglob("*"):
            if file.is_file() and "pairs" not in file.relative_to(folder).parts:
                found.append(file.read_bytes().decode("utf-8", "replace"))
    return "\n".join(found)


def test_a_sandbox_pairs_with_nobody_there(cli: HostCli, sandbox: None) -> None:
    lucille = cli.lucille()
    code = lucille.start()
    with collecting(lucille):
        ran = cli.run("--json", "pair", "provisioned", stdin=code + "\n")
    assert ran.rc == 0, ran.text
    found = cli.gate()
    assert found is not None and found.pair == lucille.name and found.opened_at is not None
    # Neither the code nor the SAS is in what it printed, nor in any file but the pair's store.
    sas = lucille.sas()
    for text in (ran.text, cli.audit(), _everything_written(cli)):
        assert code not in text and sas not in text
    assert '"event":"provisioned"' in cli.audit()
    # Only the fresh policy: the image's entrypoint enables its operations after this.
    assert "shell.run" not in cli.policy().enabled


def test_a_sandbox_that_holds_its_pair_ignores_the_code(cli: HostCli, sandbox: None) -> None:
    lucille = cli.lucille()
    with collecting(lucille):
        assert cli.run("pair", "provisioned", stdin=lucille.start() + "\n").rc == 0
    before = cli.gate()
    other = cli.lucille().start()
    for entry in (other + "\n", "", "not a code\n"):
        ran = cli.run("pair", "provisioned", stdin=entry)
        assert ran.rc == 0, ran.text
        assert "confirmed" in ran.text and cli.gate() == before


def test_a_sandbox_stopped_before_lucille_collected_goes_on_from_there(
    cli: HostCli, sandbox: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    lucille = cli.lucille()
    code = lucille.start()

    def stopped(*_: Any) -> None:
        raise link.Stopped("interrupted", "stopped")

    with monkeypatch.context() as patched:
        patched.setattr(link.Session, "wait", stopped)
        assert cli.run("pair", "provisioned", stdin=code + "\n").rc == 1
    found = cli.gate()
    assert found is not None and found.opened_at is None
    # Started again: the code was spent, and the pair it made is taken up.
    with collecting(lucille):
        ran = cli.run("pair", "provisioned", stdin=code + "\n")
    assert ran.rc == 0, ran.text
    found = cli.gate()
    assert found is not None and found.opened_at is not None


@pytest.mark.parametrize("entry", ["", "\n", "swbp1_nothing\n", "x" * 9000])
def test_a_bad_code_pairs_nothing(entry: str, cli: HostCli, sandbox: None) -> None:
    ran = cli.run("pair", "provisioned", stdin=entry)
    assert ran.rc != 0
    assert cli.held() == [] and cli.gate() is None
    assert "swbp1_nothing" not in ran.text


@pytest.mark.parametrize("option", [("--store-file",), ("--hub", "http://127.0.0.1:8765")])
def test_it_takes_no_options(option: tuple[str, ...], cli: HostCli, sandbox: None) -> None:
    ran = cli.run("--json", "pair", "provisioned", *option, stdin=cli.lucille().start() + "\n")
    assert ran.rc != 0 and "bad_options" in ran.text and cli.held() == []


def test_outside_a_sandbox_the_word_means_nothing(cli: HostCli) -> None:
    """On a user's own computer it is refused as any unknown word is, and nothing is read,
    answered or written; no environment variable changes that."""
    code = cli.lucille().start()
    ran = cli.run("--json", "pair", "provisioned", stdin=code + "\n")
    unknown = cli.run("--json", "pair", "no-such-action", stdin=code + "\n")
    assert ran.rc == unknown.rc != 0 and ran.text == unknown.text
    assert "code_in_argv" in ran.text
    assert cli.held() == [] and cli.gate() is None


def test_the_session_itself_refuses_outside_a_sandbox(cli: HostCli) -> None:
    """Not only the command line: the two calls that skip the request's nonce and the person
    each judge the sandbox themselves."""
    lucille = cli.lucille()
    dirs = paths.dirs("default")
    config = state.HostConfig(store="file")
    paths.ensure_dir(dirs.state)
    session = link.open_session(dirs, config, say=print, warn=print)
    with pytest.raises(link.Stopped, match="answers no Connect request"):
        session.accept(session.check_code(lucille.start(), config), nonce=None)
    with pytest.raises(link.Stopped, match="not a hosted sandbox"):
        session.open_provisioned("any")
    assert cli.held() == [] and cli.gate() is None
