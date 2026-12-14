"""Motion-level and state-machine invariants."""

from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

root = Path(__file__).resolve().parents[1]
p = str(root / "calibration/v56")
sys.path.insert(0, p)
from common56 import *
from route56 import Connections
from risk56 import Memory
from policy56 import Runner
from surface55 import SpatialRun

sys.path.remove(p)


def pose(x=0, y=3):
    s = next(stream(V55 / "F/0005.jsonl.gz"))["state"]
    s.update(
        footX=x,
        footY=y,
        vy=-3.0,
        vx=0.0,
        grounded=False,
        hp=100,
        blocked=False,
        dashReady=True,
        motionClip="",
        airJumpCount=0,
        rays=[16.0] * 16,
    )
    s["rays"][12] = y + s["bodyHeight"] / 2
    return s


def test_causal_height_floor_and_decay():
    m = Memory()
    a = pose(y=0.68)
    b = pose(y=0.46)
    q = pose(y=2.6)
    assert not m.warning(q, 1)
    hit = dict(contacts=[dict(uid=181, damage=8, channel="Ranged")])
    m.update(a, b, 10, hit, {181: "Ent"})
    assert not m.warning(q, 20)
    m.update(a, b, 11, hit, {})
    assert m.warning(q, 50)[0]["uid"] == 181
    q["rays"][12] = 0.7
    assert not m.warning(q, 50)
    assert not m.warning(pose(y=2.6), 1400)
    assert m.price(0, 0, 12) > m.price(6, 0, 12)


def test_steering_keeps_defence():
    m = Memory()
    m.points = [(0, 0.5, 0, 1, 9, 11)]
    s = pose(y=2.7)
    assert m.choose(s, 80, dict(code=6, defense="evade"), SimpleNamespace(support={}), True)[0] == 6
    assert m.choose(s, 80, dict(code=1, defense="none"), SimpleNamespace(support={}), False)[0] == 1


def test_carried_failure_evidence():
    m = Connections(None)
    s = pose(y=0)
    s["grounded"] = True
    m.record_command(s, 0, dict(code=96, task="fight", nav="supported_drop"))
    m.observe(s, 20)
    assert m.last_transition["changed"] == False
    assert m.tried(s, 21, 0, True) == 1
    assert m.tried(s, 420, 0, True) == 0


def test_directional_impulse():
    s = pose()
    s["vy"] = 20
    n = Connections(None)
    n.observe(s, 4)
    assert n.impulse and n.landing is None
    a, nav, path = n.guide(s, 4, dict(x=5.0, y=4.0, dx=5.0, dy=1.0), {})
    assert a == 2 and nav == "follow_impulse"


def test_a_reproduces_frozen_near_start():
    s = next(stream(V55 / "N/0001.jsonl.gz"))["state"]
    a = Runner("A", s)
    b = SpatialRun("near", s)
    da, ka = a.select()
    db, kb = b.select()
    assert ka == kb and da.get("slot") == db.get("slot")
    a.c.memory.points = [(0, 0, 0, 0, 0, 101)]
    a.c.reset_area()
    assert not a.c.memory.points and not a.c.memory.last_source
