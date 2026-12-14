"""Regress measured danger windows without turning the rollout into a control script."""

import sys
from pathlib import Path
from types import SimpleNamespace as Unit
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from journey import view
from inspectch import sample
from approach import Incoming, projections, travel
from foothold import Foothold
from terrain import Graph, Deck
from valuation import market_score
from descent import Descent
from terrace import Terrace


def get(name, i, start, end):
    for t, s, d, e in sample(name, i, None):
        if t > end:
            break
        if t >= start:
            yield t, view(s), d, e


def owner(s):
    g = Graph()
    g.current = Deck(s["footX"] - 5, s["footX"] + 5, s["footY"], 1)
    return Unit(
        g=g,
        motion=Unit(leg=None, flight=Unit(call=None), reset_flight=lambda: None),
        f=Unit(last_damage=-500),
    )


def test_moving_threat_with_zero_rigidbody_velocity():
    a = Incoming()
    hits = []
    for t, s, d, e in get("chap10", 1, 3156, 3180):
        if t == d["t"]:
            r = projections(s)[0]
            assert r["role"] == "charge" and abs(r["eta"] + t - 3181) <= 3
            if t == 3172:
                old = (d["code"], d["defense"], 0, False)
                move = a.choose(s, t, d, owner(s), old)
                assert old[0] == 9 and move[0] == 8
                assert move[1] == "preempt_charge"
                hits.append(t)
        if t == 3180:
            assert e["loss"] == 10
    assert hits == [3172]
    assert travel(0) == 0.0 and travel(100) == travel(57)


def test_visible_archer_before_long_throw():
    alarm = Incoming()
    seen = 0
    for t, s, d, e in get("chap10", 2, 1731, 1744):
        if t == 1731:
            events = projections(s)
            assert not s["orbs"] and events[0]["role"] == "line"
            assert events[0]["eta"] == 13
            assert d["code"] == 14
            step = alarm.choose(s, t, d, owner(s), (14, "none", 0, False))
            assert step[1] == "defer_for_line" and not 12 <= step[0] <= 14
            seen += 1
        if t == 1744:
            assert e["loss"] == 7
    assert seen == 1


def test_cooldown_active_escape_and_support():
    v = Foothold()
    found = 0
    for t, s, d, e in get("chap12", 0, 20398, 20440):
        if t != d["t"]:
            continue
        z = owner(s)
        result = v.choose(s, t, d, z, (d["code"], d["defense"], d["eta"], d["impact"]))
        if result[1] == "escape_on_cooldown":
            assert not s["dashReady"] and result[0] in (3, 4, 5)
            assert 6 <= d["landing_reserve"]["eta"] <= 14
            found += 1
    assert found >= 1


def test_drop_option_requires_failed_traversal():
    a = Descent()
    s = dict(footX=1.0, footY=3.0, grounded=True, blocked=False, motionClip="")
    o = dict(dx=-11.0, dy=-3.9, y=-0.9)
    d = dict(task="fight")
    z = owner(s)
    z.g.current = Deck(0.2, 1.8, 3.0, 2)
    z.g.nodes = [z.g.current]
    assert a.act(s, 200, d, o, z) is None
    z.g.crossings = [((1.1, 3.0), (1.2, 3.0), 145, 190)]
    assert a.act(s, 202, d, o, z) == (96, "pass_through")
    assert a.act(s, 206, d, o, z) == (97, "finish_descent_press")
    s["footY"] = 1.0
    s["grounded"] = False
    s["rays"] = [1.0] * 16
    assert a.act(s, 214, d, o, z)[0] == 1


def test_check_shelf_before_downward_return():
    g = Graph()
    g.current = Deck(-3.0, 8.0, 18.9, 1)
    p = Terrace()
    d = dict(
        task="explore",
        path=dict(path=[dict(mode="fall", takeoff=8.48, landing=[8.0, 21.0, 12.9, 1])]),
    )
    s = dict(grounded=True, enemyCount=0, footX=6.63, footY=18.9, rays=[12.0] * 16)
    assert p.advance(s, 0, d, dict(kind="gate", dy=6.1), g) == (1, "survey_shelf")
    assert p.advance(s | dict(enemyCount=1), 4, d, dict(kind="gate", dy=6.1), g) is None


def test_visible_gear_prior_with_and_without_pair():
    bag = dict(items=[], gold=1250)

    def item(v, x):
        return dict(name="DroppedGear/" + v + "/Dropped", x=x, y=0.8)

    stock = [item("HatredStone", 1), item("BasicCarleonArmor", 3), item("OldCross", 5)]
    rank = lambda s: [market_score(k, s, stock) for k in stock]
    assert rank(bag)[1] > rank(bag)[0]
    assert rank(dict(bag, items=["BerserkersGlove"]))[0] > rank(bag)[1]
