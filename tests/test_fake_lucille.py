"""The tests' Lucille finds the host's Connect request in every epoch Lucille reads (decisions/0002
§11.4, step 6), and a ``pair begin`` that stalls says which phase it was in.

The host stretches its code with the epoch of its own clock when it draws it. Lucille stretches it
with the epochs around its own clock's, which can be in the next epoch by the time it delivers:
the end-to-end tests run the host on the wall clock and the hub on a clock that stands where the
hub was made, so a test that starts in the last moments of an epoch has the two in different ones
(run 46174784124). A Lucille that read its own epoch's room only would deliver where the host
never reads, and ``pair begin`` would wait out its timeout.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from switchboard.testing import hub

from lucille_host import connect
from tests._cli import HostCli
from tests._host import HostEnv
from tests._lucille import EPOCH_OFFSETS, FakeLucille, NoRequest, Signer

pytestmark = pytest.mark.filterwarnings(
    "ignore:Using `httpx` with `starlette.testclient` is deprecated"
)


@pytest.fixture
def h() -> Iterator[Any]:
    with hub() as handle:
        yield handle


@pytest.fixture
def lucille(h: Any, tmp_path: Path) -> FakeLucille:
    return FakeLucille(h, tmp_path / "lucille")


@pytest.fixture
def code() -> str:
    """A connect code of this test's own, canonical."""
    return connect.draw_code()


def _key(h: Any, code: str, offset: int) -> bytes:
    return connect.stretch(code, connect.epoch(h.now) + offset)


def _hello(lucille: FakeLucille, key: bytes) -> None:
    """Post the host's hello into the drop room of ``key``, as ``pair begin`` does."""
    lucille.drop(key, connect.HELLO)


def test_lucille_reads_the_four_epochs_lucille_reads() -> None:
    assert EPOCH_OFFSETS == (0, -1, 1, -2)


# Named here, not read from EPOCH_OFFSETS, so that a shorter list there fails these too.
@pytest.mark.parametrize("offset", [0, -1, 1, -2])
def test_deliver_answers_a_request_in_any_epoch_lucille_reads(
    h: Any, lucille: FakeLucille, code: str, offset: int
) -> None:
    # A hub made in the last second of an epoch, and a host that draws its code in the next: the
    # hello is in the room of E+1 of Lucille's clock, and the code must go there.
    _hello(lucille, _key(h, code, offset))
    lucille.deliver(connect.shown(code), Signer())
    assert lucille.delivered == (connect.epoch(h.now) + offset, offset)
    for other in [0, -1, 1, -2]:
        bodies = [row.get("body") for row in lucille.read_drop(_key(h, code, other))]
        if other == offset:
            assert bodies[0] == connect.HELLO and len(bodies) == 2
        else:
            assert bodies == []


def test_deliver_follows_lucilles_clock(h: Any, lucille: FakeLucille, code: str) -> None:
    # Lucille's clock an epoch behind the hub's: the hub's epoch is E+1 of Lucille's.
    _hello(lucille, _key(h, code, 0))
    lucille.clock = lambda: h.now - connect.EPOCH_SECONDS
    lucille.deliver(connect.shown(code), Signer())
    assert lucille.delivered == (connect.epoch(h.now), 1)


def test_no_hello_is_no_request(lucille: FakeLucille, code: str) -> None:
    with pytest.raises(NoRequest, match="epochs none of Lucille's clock"):
        lucille.deliver(connect.shown(code), Signer())
    assert lucille.name is None and lucille.delivered is None


def test_a_hello_in_two_rooms_is_no_request(h: Any, lucille: FakeLucille, code: str) -> None:
    # A decoy hello beside the host's: Lucille reads all four rooms, and delivers into none.
    _hello(lucille, _key(h, code, 0))
    _hello(lucille, _key(h, code, -1))
    with pytest.raises(NoRequest, match=r"epochs \+0, -1 of Lucille's clock"):
        lucille.deliver(connect.shown(code), Signer())
    assert lucille.name is None and lucille.delivered is None
    assert len(lucille.read_drop(_key(h, code, 0))) == 1


def test_an_epoch_named_is_delivered_in_whatever_the_rooms_hold(
    h: Any, lucille: FakeLucille, code: str
) -> None:
    at = connect.epoch(h.now) + 5
    lucille.deliver(connect.shown(code), Signer(), at_epoch=at)
    assert lucille.delivered == (at, None)
    assert len(lucille.read_drop(connect.stretch(code, at))) == 1


@pytest.fixture
def cli(
    host_env: HostEnv,
    h: Any,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[HostCli]:
    host = HostCli(h, host_env, tmp_path, capsys, monkeypatch)
    yield host
    host.stopping.set()


def test_a_pair_begin_that_stalls_says_which_phase_it_was_in(cli: HostCli, h: Any) -> None:
    # Lucille's code delivered into another epoch's room: the host waits for it in its own.
    here = connect.epoch(h.now)
    with pytest.raises(AssertionError) as stalled:
        cli.connect(cli.lucille(), at_epoch=here + 1, timeout=2.0)
    said = str(stalled.value)
    assert said.startswith("lucille-host ('pair', 'begin') did not end in 2.0 s\n")
    assert f"pair begin: waiting for the delivery in the drop room of epoch {here}; " in said
    assert "last read ok" in said
    assert f"Lucille: delivered in the drop room of epoch {here + 1}; " in said
    assert said.endswith("its pairing is waiting")


def test_a_pair_begin_that_answered_says_so(cli: HostCli, h: Any) -> None:
    lucille = cli.lucille()
    ran = cli.connect(lucille)
    assert ran.rc == 0, ran.text
    assert cli.phase(lucille) == (
        "pair begin: no request kept any more: answered, so showing the SAS, or ended\n"
        f"Lucille: delivered in the drop room of epoch {connect.epoch(h.now)}, +0 from its "
        "clock's; its pairing is paired"
    )
