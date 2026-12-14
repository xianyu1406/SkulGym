"""Old trials are evidence only. Verify causal changes at the first feasible moment."""

from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from inspectch import sample
from journey import view
from overhead import projected, features
from safe_air import FlightGuard
from terrain import Graph, Deck
from intercept import Interceptor


def cue(n, i, t):
    for stamp, s, d, e in sample(n, i, None):
        if stamp == t:
            return view(s), d, e
    raise AssertionError(t)


def test_hold_double_over_measured_landing_plane():
    s, d, e = cue("chap10", 0, 539)
    assert not s["grounded"] and s["airJumpCount"] == 0
    assert d["nav"] == "fly_double" and d["code"] == 5
    g = Graph()
    agent = SimpleNamespace(g=g, motion=SimpleNamespace(flight=SimpleNamespace(last=-200)))
    proposal = FlightGuard().choose(s, 539, d, agent, (5, "none", 0, False))
    assert proposal == (2, "land_below_roof", 0, False)
    assert 0.0 < features(s, d)["down"] < 0.15
    before = cue("chap10", 0, 548)[2]
    assert before["loss"] == 10 and before["ledger"]["contacts"][0]["channel"] == "Ranged"
    # A higher target requiring a second jump is not suppressed.
    q = d | dict(path=d["path"] | dict(air_target=[s["footX"] + 1.2, s["footY"] + 1.4]))
    assert FlightGuard().choose(s, 539, q, agent, (5, "none", 0, False))[0] == 5


def test_geometry_translation_and_observed_gravity():
    s, d, e = cue("chap10", 0, 903)
    q = features(s, d)
    dx = 31.57
    dy = -105
    old = d["path"]["air_target"]
    q2 = features(
        s | dict(footX=s["footX"] + dx, footY=s["footY"] + dy),
        d | dict(path=d["path"] | dict(air_target=[old[0] + dx, old[1] + dy])),
    )
    assert q == q2
    assert q["ceiling"] and q["v"] > 11
    after, _, _ = cue("chap10", 0, 907)
    assert projected(s["vy"], 4) == pytest.approx(after["footY"] - s["footY"], abs=0.015)
    g = Graph()
    g.nodes = [Deck(s["footX"] + 1.6, s["footX"] + 5.7, s["footY"] - 2.9, 1)]
    agent = SimpleNamespace(g=g, motion=SimpleNamespace(flight=SimpleNamespace(last=-200)))
    u = FlightGuard()
    before = (2, "none", 0, False)
    assert u.choose(s, 903, d, agent, before)[:2] == (8, "limit_ascent")
    assert FlightGuard().choose(s | dict(dashReady=False), 903, d, agent, before) == before


def test_rollback_umbrella_preserves_active_evasion():
    s, d, e = cue("chap10", 0, 539)
    before = (7, "evade", 3, True)
    assert FlightGuard().choose(s, 539, d, None, before) == before


def test_sword_wave_requires_more_than_first_dash():
    s, d, e = cue("chap10", 3, 13361)
    assert "SwordEnergy_Ready" in s["enemyMotionClips"]
    step = Interceptor().defend(s, 13361, d, None)
    assert step[0] == 4 and step[1] == "lift_sweep"
    assert "map" not in s and "seed" not in s and "exitTypes" not in s
