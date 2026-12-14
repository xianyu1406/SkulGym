"""Closed observation streams. These tests do not claim natural entry or successful runs."""

import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from journey import Whole, view
from inspectch import sample
from basech import runs, LOG, batch


import subprocess


@pytest.mark.parametrize("identifier", [5, 20, 22])
def test_chapter_handoff_to_the_same_fighter(identifier):
    # Reproduce the original integration with its preserved controller, so
    # intentional safety interventions do not silently change the benchmark.
    src = LOG / "versions" / "entry01" / "calibration" / "ch1"
    script = """import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from journey import Whole, view
from inspectch import sample
from basech import runs
assert Path(sys.modules["journey"].__file__).resolve().parent==Path(sys.argv[1]).resolve()
def verify_prior(identifier):
    m = runs("dev02")[identifier]
    actor = Whole(m["arm"])
    count = 0
    dead = set()
    for t, s, d, e in sample("dev02", identifier, None):
        if t == 0:
            actor.observe(view(s), t)
        if t == d["t"]:
            plan = actor.current(s, t, "combat", False)
            assert all(d.get(k) == plan.get(k) for k in ("task", "code", "nav", "slot")), (
                t,
                d["nav"],
                plan["nav"],
            )
            dx = s["footX"]
            elapsed = 0
            count += 1
        if e["transition"]:
            break
        nxt = e["state"]
        event = actor.tick(view(s), view(nxt), t + 1)
        assert event["ledger"] == e["ledger"]
        elapsed += nxt["dt"]
        if t % 4 == 3:
            actor.speed = (nxt["footX"] - dx) / max(0.001, elapsed)
        for k in event["deaths"]:
            assert k not in dead
            dead.add(k)
    assert count > 100 and d["task"] == "exit"

verify_prior(int(sys.argv[2]))
"""
    subprocess.run([sys.executable, "-IB", "-c", script, str(src), str(identifier)], check=True)


@pytest.mark.parametrize(("identifier", "at", "command"), [(5, 296, 9), (22, 1260, 10)])
@pytest.mark.parametrize("prior_only", [True, False])
def test_preserve_dash_for_imminent_threat(identifier, at, command, prior_only):
    m = runs("dev02")[identifier]
    actor = Whole(m["arm"])
    # The original first-deviation test stays exact. Also exercise the full
    # controller under teacher forcing, including the preceding guard.
    actor.options = dict(reserve=not prior_only, ledge=True, terrace=False, air_limits=False)
    first_change = None
    for t, s, d, e in sample("dev02", identifier, None):
        if t == 0:
            actor.observe(view(s), t)
        if t == d["t"]:
            actual = actor.current(s, t, "combat", False)
            if t == at:
                if not prior_only and identifier == 22:
                    assert first_change == (228, 0, "finish_guard")
                assert actual["defense"] == "reserve_cast"
                assert d["code"] in (13, 14) and actual["code"] == command
                assert d["slot"] == actual["slot"]
                assert 0 < min(h["eta"] for h in actual["proactive"]) <= 12
                return
            if prior_only:
                assert actual["code"] == d["code"]
            elif first_change is None and actual["code"] != d["code"]:
                first_change = (t, actual["code"], actual["defense"])
                assert identifier == 22 and first_change == (228, 0, "finish_guard")
                assert s["motionClip"] == "Dash"
            x = s["footX"]
            elapsed = 0
        s2 = e["state"]
        events = actor.tick(view(s), view(s2), t + 1)
        assert e["ledger"] == events["ledger"]
        elapsed += s2["dt"]
        if t % 4 == 3:
            actor.speed = (s2["footX"] - x) / max(0.001, elapsed)
    raise AssertionError("missing window")
