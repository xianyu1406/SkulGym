"""A late projectile while the dash animation is visible but evasion has expired."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from journey import view
from inspectch import sample
from cover import Relayed
from safe_air import FlightGuard
from terrain import Graph
from steer import Motion
from types import SimpleNamespace


def test_continued_protection_requires_fresh_observation():
    p = Relayed(["Yggdrasil"])
    changed = []
    for t, s, d, e in sample("chap16", 0, None):
        if t == d.get("t") and d["task"] == "boss":
            v = p.plan(view(s), t, None)
            if v["nav"] == "extend_evasion":
                changed.append(t)
                assert s["motionClip"] == "Dash" and not s["evasion"] and s["dashReady"]
                assert d["nav"] == "align" and v["code"] in (7, 8)
                assert s["orbs"]
    assert changed == [36321]
    assert e["loss"] == 1 and e["ledger"]["overflow"] == 5


def test_periodic_damage_has_physical_escape_before_third_loss():
    g = Graph()
    a = SimpleNamespace(g=g, motion=Motion(g, "probe"))
    escape = FlightGuard()
    movements = []
    seen = set()
    for t, s, d, e in sample("chap15", 3, None):
        if t < 19200:
            continue
        g.trace(s, t)
        seen.update(s["enemyIds"])
        if t == d["t"]:
            g.update(s, t)
            v = escape.recovery(view(s), t, a)
            if v:
                assert movements == [21110, 21171]
                assert t < 21232 and v[1] == "line_up_escape"
                assert escape.climb["landing"].y > s["footY"] + 2.5
                return
        if e["loss"] and t >= 21110:
            movements.append(t)
        escape.observe(view(e["state"]), t + 1, e["ledger"], seen)
    raise AssertionError("no physical exit")
