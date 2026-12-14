"""HP accounting edge cases independent of client, model, and telemetry replay."""

from pathlib import Path
import sys
import pytest

code = str(Path(__file__).resolve().parents[1] / "calibration/v56")
sys.path.insert(0, code)
from ledger56 import account

sys.path.remove(code)


def state(hp, taken=0, z=0, events=(), uid=7):
    return dict(hp=hp, taken=taken, shield=z, events=list(events), playerId=uid)


def hit(a, b, z=0, w=0, src=1, **extra):
    return [
        dict(kind=k, hp=v, shield=shield, dst=7, move=0, shot=0, src=src, dead=(not v), **extra)
        for k, v, shield in [("prehp", a, z), ("health", b, w)]
    ]


@pytest.mark.parametrize(
    "before,after,expected",
    [
        (state(3), state(0, 10, 0, hit(3, 0)), (3, 0, 0, 7, 0)),
        (state(57, 0, 30), state(57, 4, 26, hit(57, 57, 30, 26)), (0, 0, 4, 0, 0)),
        (state(80), state(77, 10, 0, hit(80, 70)), (10, 7, 0, 0, 0)),
        (state(80), state(74, 12, 0, hit(80, 70) + hit(76, 74)), (12, 6, 0, 0, 0)),
        (state(80), state(74, 6, 0, hit(80, 76) + hit(76, 74, src=10)), (6, 0, 0, 0, 0)),
        (state(100), state(100, 0, 0, hit(100, 100, immune=True)), (0, 0, 0, 0, 0)),
        (state(100), state(100), (0, 0, 0, 0, 0)),
        (state(58, 0, 2), state(52, 8, 0, hit(58, 52, 2, 0)), (6, 0, 2, 0, 0)),
        (state(1, 0, 2), state(0, 10, 0, hit(1, 0, 2, 0)), (1, 0, 2, 7, 0)),
        (state(60), state(60, 4), (0, 0, 0, 0, 4)),
        (state(63, 20), state(63, 20), (0, 0, 0, 0, 0)),
    ],
)
def test_receipts(before, after, expected):
    r = account(before, after)
    assert tuple(r[k] for k in ("damage", "heal", "shield", "overflow", "residual")) == expected
    assert len(r["contacts"]) == len(after["events"]) // 2


def test_incomplete_technical_receipt():
    r = account(state(56), state(50, 8, 0, hit(56, 50)[1:]))
    assert r["unmatched"] == 1 and r["untied"] == 6 and not r["contacts"] and r["residual"] == 2


def test_change_of_player_is_not_a_heal():
    r = account(state(2, 90), state(100, 0, uid=6))
    assert r["identity"] == 1 and r["heal"] == 0 and r["residual"] == -90
