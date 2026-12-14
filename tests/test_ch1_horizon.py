"""Recover two obstruction cases. Graph contents here are reconstructed from preceding
observations only. No seed, map, or trial index is a policy argument."""

from pathlib import Path
import sys
from types import SimpleNamespace as Unit
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from journey import view
from inspectch import sample
from terrain import Graph, entities
from horizon import Horizon
from ch1_stride import Continuity
from approach import projections


@pytest.mark.parametrize("index,when,way", [(0, 27061, 1), (1, 21247, -1)])
def test_higher_gate_and_obscured_actor(index, when, way):
    g = Graph()
    last_output = 0
    for t, s, d, e in sample("chap13", index, None):
        if t < when - 6200:
            continue
        if e["transition"]:
            g = Graph()
            last_output = t
            continue
        if t < when and e["dealt"]:
            last_output = t
        g.trace(s, t)
        if t != d["t"]:
            continue
        g.update(s, t)
        if t == when:
            action = Horizon()
            z = view(s)
            known = g.search(z["footX"], t)
            o = d.get("object") or next(q for q in entities(z) if q["uid"] == d["slot"])
            step = action.sample(
                z, t, g, o, known, Unit(started=when - 3000, f=Unit(last_damage=last_output))
            )
            assert step and step[0].mode == "rise"
            assert step[0].dst.y > z["footY"] + 2.5 and (step[0].target - z["footX"]) * way > 5
            assert d["nav"] in ("approach_pad", "walk_through")
            return
    raise AssertionError("missing decision")


def test_legal_response_in_expiring_dash():
    a = Continuity()
    for t, s, d, e in sample("chap13", 0, None):
        if t < 17060:
            continue
        if t == 17088:
            assert s["motionClip"] == "Dash" and t - a.used == 16
            assert not s["evasion"] and s["dashReady"]
            assert d["code"] == 2
        if t == 17092:
            assert d["code"] == 2 and d["approaching"] == projections(view(s))
            assert s["motionClip"] == "Dash" and not s["evasion"]
            from terrain import Deck

            g = Graph()
            g.current = Deck(*d["site"])
            owner = Unit(g=g)
            vote = a.act(view(s), t, d, owner, (d["code"], d["defense"], d["eta"], d["impact"]))
            assert vote[1] == "bridge_evasion" and vote[0] in (7, 8)
            return
        a.receipt(view(e["state"]), t + 1, e)
    raise AssertionError("missing dash")
