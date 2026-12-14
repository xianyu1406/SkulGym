"""Archived navigation failures, no access to a stage identifier inside any policy."""

from pathlib import Path
import sys
import pytest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from journey import view
from terrain import Graph
from inspectch import sample
from ascent import Ascent
from vent import Vent
from steer import Motion


def previous(name, i, start, tick):
    g = Graph()
    for t, s, d, e in sample(name, i, None):
        if t < start or e["transition"]:
            continue
        g.trace(s, t)
        if t != d["t"]:
            continue
        g.update(s, t)
        if t == tick:
            known = g.search(s["footX"], t) if s["grounded"] else {}
            return SimpleNamespace(g=g, motion=Motion(g, "probe"), latest_contact=-300), view(s), d
    raise AssertionError(tick)


def test_solid_obstruction_seek_opening():
    a, s, d = previous("chap13", 2, 19801, 21813)
    v = Vent()
    assert s["cleared"] and s["enemyCount"] == 0 and d["task"] == "explore"
    answer = v.correct(s, 21813, d, d["object"], a)
    assert answer == (96, "cross_below")
    assert v.proposal["base"].kind == 2
    assert v.proposal["point"] > s["footX"]
    assert a.g.headroom(v.proposal["point"], v.proposal["base"].y) > 4
    assert not v.correct(s | dict(enemyCount=2), 21817, d, d["object"], a)


def test_vertical_bypass_lip():
    a, s, d = previous("chap14", 0, 30369, 33121)
    v = Ascent()
    assert d["task"] == "exit" and d["nav"] == "survey_upper"
    o = d["object"]
    assert o["active"] and o["gate"] and o["dy"] > 10
    assert s["grounded"] and not s["blocked"]
    actual = v.guide(s, 33121, d, a, o)
    assert actual == (4, "ascend_step")
    assert 1.7 < v.flight["y"] - s["footY"] < 2.2
    assert v.flight["aim"] < s["footX"]
    assert v.guide(s, 33122, d, a, o | dict(popup=True)) is None


def test_disjoint_ceiling_is_not_a_tall_wall():
    g = Graph()
    g.wall[100] = {5, 8, 12, 17, 21, 86, 94, 118}
    assert Ascent().wall_top(g, 10.0, 0.0) == pytest.approx(2.14)
    # A full vertical wall is not immediately climbable.
    g.wall[100].update(range(20, 62))
    assert Ascent().wall_top(g, 10.0, 0.0) is None
