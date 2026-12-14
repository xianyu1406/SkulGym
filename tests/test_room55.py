"""V5.5 regressions use isolated real frame records, never launch the game."""

from pathlib import Path
import sys
import copy
import pytest

ROOT = Path(__file__).resolve().parents[1]
folder = str(ROOT / "calibration/v55")
sys.path.insert(0, folder)
from common55 import V54, stream, obj, entities, CFG
from progress55 import Wave
from travel55 import Travel
from control55 import Controller, models
from episode55 import Run

sys.path.remove(folder)


def frames(i):
    return (r["state"] for r in stream(V54 / "R" / f"{i:04}.jsonl.gz") if r["kind"] == "frame")


def test_temporary_and_final_empty():
    w = Wave()
    for t, s in enumerate(frames(1), 1):
        w.observe(s, t, t > 2468)
        if t == 384:
            assert w.zero == 384 and w.confirmed is None
        if t == 385:
            assert w.zero is None and w.kind == "between"
        if t == 409:
            assert w.kind == "engaged" and w.wave >= 2
        if t == 2190:
            assert w.zero == 2190
        if t == 2468:
            assert w.kind == "reward" and w.zero == 2190
        if t == 2632:
            assert w.kind == "gate" and s["enemyCount"] > 0
    assert w.revoked >= 1


def test_geometry_regression():
    points = [s for t, s in enumerate(frames(2), 1) if t >= 2200]
    assert max(s["footX"] for s in points) - min(s["footX"] for s in points) < 1e-6
    assert sum(not s["grounded"] and r["grounded"] for s, r in zip(points, points[1:])) == 22
    s = next(s for s in points if s["grounded"])
    g = Travel()
    g.sample(s, 0)
    target = next(o for o in obj(s) if o["gate"])
    c, nav, p = g.guide(s, 0, target)
    assert p["method"] in ("intermediate", "survey_edge")
    assert abs(p["aim"][0] - s["footX"]) > 0.65
    assert c != 3
    for j in range(2):
        if j:
            g.guide(s, 100 * j, target)
        assert g.takeoff is not None
        g.observe(s, 100 * j + 72)
    assert g.ban and g.last_report["failed"]
    assert g.last_report["repeat"] == 2


@pytest.mark.parametrize("i", [0, 3, 5, 7])
def test_old_gear_left_on_floor(i):
    seen = 0
    for s in frames(i):
        seen = max(seen, sum(1 for q in obj(s) if q["category"] == "DroppedGear" and q["active"]))
        if (
            seen
            and s["grounded"]
            and not s["blocked"]
            and any(x["category"] == "DroppedGear" and x["active"] for x in obj(s))
        ):
            c = Controller()
            c.wave.kind = "gate"
            c.wave.confirmed = 1
            c.claimed = "Chest"
            c.claim_tick = 1
            name, target = c.objective(s, 300)
            assert name == "gear" and target["category"] == "DroppedGear"
            assert not c.picked
            break
    assert seen >= 1


def test_initial_empty_then_one_actor():
    s = next(frames(1))
    c = Controller()
    q = copy.deepcopy(s)
    for key in ("enemyIds", "enemyNames", "enemyMotionClips", "enemies"):
        q[key] = []
    q["enemyCount"] = 0
    q["cleared"] = True
    c.observe(q, 0)
    assert c.act(q, 0)["task"] != "exit" and c.wave.confirmed is None
    for key in ("enemyIds", "enemyNames", "enemyMotionClips"):
        q[key] = s[key][:1]
    q["enemies"] = s["enemies"][:13]
    q["enemyCount"] = 1
    q["cleared"] = False
    c.observe(q, 4)
    assert c.act(q, 4)["slot"] == q["enemyIds"][0]


def test_current_policy_does_not_use_episode_metadata():
    s = next(frames(0))
    z = dict(s, map="Unrelated", seed=700, room=1000, frame=s["frame"] + 87)
    a, b = Controller(), Controller()
    for c, v in [(a, s), (b, z)]:
        c.observe(v, 0)
    assert a.act(s, 0) == b.act(z, 0)


def test_danger_overrides_interaction():
    s = next(frames(0))
    s.update(
        motionClip="",
        dashReady=True,
        orbs=[dict(id=1, src=-51, x=s["footX"] + 0.65, y=s["footY"] + 0.2, vx=-0.1, vy=0)],
    )
    c = Controller()
    key, reason, eta, _ = c.defend(s, 200, dict(base=98, task="exit"))
    assert key == 6 and reason == "evade" and 0 < eta <= 5
    s.update(motionClip="Dash", dashReady=False)
    key, reason, eta, _ = c.defend(s, 204, dict(base=10, task="fight"))
    assert key == 0 and reason == "hold"


def test_real_network_registry():
    from control55 import observed

    s = next(frames(0))
    assert not {"map", "seed", "room", "route", "exitTypes", "wins", "trial", "nextSkull"} & set(
        observed(s)
    )
    for arm in ("student", "critic", "near", "budget", "neural_hold", "no_hold"):
        c = Controller(arm)
        c.observe(s, 0)
        d = c.act(s, 0)
        assert d["slot"] in s["enemyIds"]
        assert len(d["candidates"]) == s["enemyCount"]


def test_recovery_on_new_evidence():
    s = next(frames(0))
    s["motionClip"] = ""
    s["dashReady"] = True
    c = Controller()
    c.observe(s, 0)
    s["orbs"] = [dict(id=100, src=-997, x=s["footX"] + 0.64, y=s["footY"] + 0.3, vx=-0.10, vy=0)]
    d = c.act(s, 4)
    assert d["defense"] == "evade" and d["code"] == 6
    if d["base"] != 6:
        s["orbs"].clear()
        q = c.act(s, 8)
        assert q["return_from"] == "fight"


def test_real_gear_evidence():
    for row in stream(ROOT / "reports-v5.5/D0/0000.jsonl.gz"):
        if row["kind"] == "frame" and row["state"]["items"]:
            name = row["state"]["items"][0]
            break
    assert name
    assert any(
        r["kind"] == "frame" and r["arrived"] and name in r["state"]["items"]
        for r in stream(ROOT / "reports-v5.5/D0/0000.jsonl.gz")
    )


def test_shared_drop_category_does_not_allow_head():
    # A real tombstone and an item chest both create the same object class.
    record = ROOT / "reports-v5.5/K/0009.jsonl.gz"
    s = next(
        r["state"]
        for r in stream(record)
        if r["kind"] == "frame"
        and any(o["category"] == "DroppedGear" and o["active"] for o in obj(r["state"]))
    )
    c = Controller()
    c.wave.kind = "gate"
    c.wave.confirmed = 1
    c.claimed = "Grave"
    c.claim_tick = 1
    assert c.objective(s, 1000)[0] != "gear"
    assert c.mission(s, 1000)["base"] != 98 or not any(
        a["popup"] for a in obj(s) if a["category"] == "DroppedGear"
    )
    c.claimed = None
    assert c.objective(s, 1000)[0] != "gear"
