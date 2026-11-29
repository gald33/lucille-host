"""``--shard K/N``: run part K of N of the suite, so that CI can give each part a step and a time
limit of its own (decisions/0002 §19, the ``suite`` check of ``tools/macos/check_app.py``).

The parts are cut by test, in the order pytest collects them: the test at place ``j`` (from 0) is
in part ``j % N + 1``. Pytest itself collects the whole suite in every part and deselects the rest,
so the N parts together are exactly the suite a run without ``--shard`` collects, each test in one
part only, whatever tests are added. Every file is spread over all the parts, so each part takes
about 1/N of the suite's time however the slow tests are spread between files, give or take the
few slowest single tests, which take a minute or two together. A file's tests run in the order they
would in the whole suite, and a module-scoped fixture is set up once in each part that has a test
of that module. A file whose collection is skipped has no tests to deselect, and shows as skipped
in every part.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final, TypeVar

_SPEC: Final = re.compile(r"([1-9][0-9]*)/([1-9][0-9]*)")

_T = TypeVar("_T")


def parse_shard(spec: str) -> tuple[int, int]:
    """``K/N`` as ``(K, N)``, with ``1 <= K <= N``; anything else raises ValueError."""
    match = _SPEC.fullmatch(spec)
    if match is None:
        raise ValueError(f"--shard takes K/N, such as 2/3, not {spec!r}")
    index, count = int(match.group(1)), int(match.group(2))
    if index > count:
        raise ValueError(f"--shard {spec}: there is no part {index} of {count}")
    return index, count


def in_shard(items: Sequence[_T], index: int, count: int) -> tuple[list[_T], list[_T]]:
    """The items of part ``index`` of ``count``, and the others, each in collection order."""
    keep = [item for place, item in enumerate(items) if place % count == index - 1]
    drop = [item for place, item in enumerate(items) if place % count != index - 1]
    return keep, drop
