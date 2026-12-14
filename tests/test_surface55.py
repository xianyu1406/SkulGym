"""Procedural geometry, mirrored orientation, interruption-safe routing."""

import math
import sys
from pathlib import Path
import pytest

base = str(Path(__file__).resolve().parents[1] / "calibration/v55")
sys.path.insert(0, base)
from surface55 import Surfaces, waypoint, SpatialController

sys.path.remove(base)


def observe(x, y, direction, ceiling=16, blocked=False, ground=True, v=0):
    rays = [16.0] * 16
    rays[4] = ceiling
    if blocked:
        rays[0 if direction > 0 else 8] = 0.30
    return dict(
        x=x,
        y=y,
        footX=x,
        footY=y,
        bodyHeight=0.86,
        grounded=ground,
        vy=v,
        enemyIds=[],
        enemyNames=[],
        enemies=[],
        enemyMotionClips=[],
        objectNames=[],
        objects=[],
        rays=rays,
        motionClip="",
        localSurface=[],
        airJumpCount=0,
        dashReady=True,
        facing=direction,
    )


@pytest.mark.parametrize("sign", [-1, 1])
def test_probe_corridor_first(sign):
    nav = Surfaces()
    target = (sign * 11, 7.0)
    s = observe(0, 0, sign, 3.8, True)
    nav.record(s, 0)
    nav.sample(s, 0)
    key, reason, _ = nav.guide(s, 0, waypoint(s, target))
    assert reason == "seek_sky"
    assert key == (1 if sign > 0 else 2)
    s = observe(-sign * 1.0, 0, sign)
    nav.record(s, 16)
    nav.sample(s, 16)
    cmd, why, path = nav.guide(s, 16, waypoint(s, target))
    assert cmd == 3 and why == "rise"
    assert path["method"] == "survey"
    nav.cancel(16)
    assert nav.launch is None and nav.takeoff is None


@pytest.mark.parametrize("sign", [-1, 1])
def test_visible_intermediate(sign):
    nav = Surfaces()
    s = observe(1.5, 0, sign)
    s["localSurface"] = [12 if sign > 0 else 36, 3600, -2]
    nav.record(s, 0)
    nav.sample(s, 0)
    target = waypoint(s, (s["x"] + sign * 8, 7.0))
    cmd, why, path = nav.guide(s, 0, target)
    assert why == "rise" and path["method"] == "platform"
    assert cmd == 5 if sign > 0 else cmd == 4
    assert 2.9 < path["aim"][1] < 3.5
    s = observe(s["x"] + 1.58 * sign, 2.3, sign, ground=False, v=0.5)
    nav.sample(s, 20)
    cmd, why, path = nav.guide(s, 20, waypoint(s, (1.5 + sign * 8, 7.0)))
    assert 3 <= cmd <= 5 and why == "rise_again"


def test_missing_evidence_rejected():
    nav = Surfaces()
    s = observe(0, 0, 1)
    del s["localSurface"]
    with pytest.raises(RuntimeError):
        nav.record(s, 0)
    s["localSurface"] = [1, 2]
    with pytest.raises(ValueError):
        nav.record(s, 0)
