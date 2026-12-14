"""Counterexamples retired from an unsuccessful full evaluation.
These records are used only after all ten trials were sealed and failed the gate.
"""

from pathlib import Path
from types import SimpleNamespace as Unit
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from basech import LOG, read
from clearance import Clearance
from inspectch import sample
from terrain import Graph, entities
from journey import Whole, view


def test_spent_register():
    q = read(LOG / "results/final01/chapter-proof.json")
    assert q["version"] == "chapter-eval" and not q["passed"] and q["total"] == 10
    d = read(LOG / "registration/chap17.json")
    old = read(LOG / "registration/final01.json")
    assert d["kind"] == "chapter-dev" and d["development_recheck"] == "final01"
    assert [p["seed"] for p in d["plan"]] == [p["seed"] for p in old["plan"]]
    assert d["time"] > read(LOG / "runs/final01/session.json")["finished"]


def test_active_grave_is_not_a_second_prompt():
    for t, s, d, e in sample("final01", 9, None):
        if t != 3436:
            continue
        pilot = Whole("climbguard")
        pilot.observe(view(s), t)
        pilot.supply.tried["Grave/MapReward/Grave(Clone)"] = 2
        q = pilot.current(s, t, "reward", True)
        assert d["code"] != 98 and q["code"] == 98
        assert q["object"]["popup"] and q["object"]["category"] == "Grave"
        assert not q["object"]["gate"] and q["task"] == "supply"
        return
    raise AssertionError("scene not found")


@pytest.mark.parametrize("i,first,tick", [(1, 2363, 5623), (5, 27799, 28171)])
def test_hidden_lip_estimate(i, first, tick):
    g = Graph()
    for t, s, d, e in sample("final01", i, None):
        if t < first or e["transition"]:
            continue
        g.trace(s, t)
        if t != d["t"] or not s["grounded"]:
            continue
        g.update(s, t)
        if t != tick:
            continue
        o = d.get("object") or next(a for a in entities(s) if a["uid"] == d.get("slot"))
        plan = Clearance().estimate(view(s), t, g, o)
        assert plan is not None and 1.05 <= plan["span"] <= 6.15
        assert plan["level"] - s["footY"] == pytest.approx(3, abs=0.25)
        assert plan["aim"] > plan["edge"] > s["footX"]
        if i == 1:
            assert Clearance().estimate(view(s) | dict(dashReady=False), t, g, o) is None
        return
    raise AssertionError("missed geometric sample")
