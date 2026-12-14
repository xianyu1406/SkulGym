"""Projectile lifecycle, clock, observation and parity invariants."""

import sys
from pathlib import Path
import torch
import pytest
import numpy as np
from skulgym.volley.agent import VolleyGym, SkulAgent53
from skulgym.volley.core import Volley, Engine53, LIB, setup, L
from skulgym.volley.policy import Guard, features, correct, rule
from skulgym.mob.network import baseline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration/v53"))
from common53 import OUT, read
from threat53 import Tracker, actors, context, options, predict, warn
from world53 import room, branch, decision
from match53 import pair_events
from roll53 import policy, ARMS
from score53 import hp_events

sys.path.pop(0)


def simple(cap=12, auto=False, horizon=720):
    case = dict(
        origin=12000,
        bounds=[-7636, 7769],
        actors=[dict(id=i + 1, x=4000 + 800 * i, goal=int(i < 3), delay=500) for i in range(4)],
    )
    bank = setup([case], "cpu", cap=4, projectiles=cap)
    return VolleyGym(bank, "cpu", repeat=1, auto=auto, horizon=horizon)


def projectile(e, slot=0, delta=0, dx=0, owner=3):
    eng = e.engine
    x = int(eng.s[0, L.X] - 67) * 100
    eng.shots[0, slot] = torch.tensor([slot + 1, owner, x + delta, 21000, dx, 0, 2, 1])


def step(e, action=0):
    return e.step(torch.tensor([action]))


def test_overflow_never_silent():
    e = simple(5)
    e.engine.keeper[0, 0] = torch.tensor([1, 1130000, 300000, 129])
    _, _, _, _, m = step(e)
    assert m["overflow"].item() == 1
    with pytest.raises(OverflowError):
        e.engine.check()


@pytest.mark.parametrize("capacity", [6, 12, 24, 32])
def test_independent_shots_after_owner_and_identity(capacity):
    e = simple(capacity)
    e.engine.keeper[0, 0] = torch.tensor([11, 500000, 300000, 129])
    a, _, _, _, m = step(e)
    assert a["mask"].sum() == 6
    assert len(torch.unique(e.engine.shots[0, :6, 0])) == 6
    assert m["projectiles"][0, 0, 0]
    e.engine.keeper.zero_()
    x = e.engine.shots.clone()
    step(e)
    assert (e.engine.shots[0, :6, 2:4] == x[0, :6, 2:4] + x[0, :6, 4:6]).all()
    assert a["projectiles"].shape == (1, capacity, 18)
    e.engine.shots[:, :, 6] = 103
    assert not step(e)[0]["mask"].any()


def test_multicontact_and_temporary_visibility():
    e = simple()
    projectile(e)
    projectile(e, 1)
    e.engine.shots[0, 0, 7] = 0
    assert e.observation()["mask"].sum() == 1
    _, _, term, _, m = step(e)
    assert m["keeper_loss"] == 14 and m["melee_loss"] == 0 and m["contact"] == 2 and not term
    assert not step(e)[4]["loss"].any()
    assert e.harm.item() == 14


def test_dodge_and_last_protected_tick():
    e = simple()
    projectile(e)
    _, _, _, _, m = step(e, 6)
    assert m["evaded"].item() == 1 and m["loss"].item() == 0
    e.engine.s[0, L.SAFE] = 0
    projectile(e)
    assert step(e)[4]["keeper_loss"].item() == 7


def test_one_step_geometry_threshold():
    for dx in (56757, 56758, -56757, -56758):
        e = simple()
        projectile(e, delta=dx)
        assert step(e)[4]["loss"].item() == (7 if abs(dx) <= 56757 else 0)


def test_restore_full_salvo_and_local_reset():
    e = simple()
    projectile(e, delta=-80000, dx=10000)
    s = e.save_state()
    a = step(e)[0]
    e.load_state(s)
    b = step(e)[0]
    for k in a:
        assert torch.equal(a[k], b[k])
    batch = VolleyGym(e.bank, "cpu", n=2)
    batch.engine.shots[:, 0] = e.engine.shots[0, 0]
    batch.reset(mask=torch.tensor([True, False]))
    assert not batch.observation()["mask"][0].any() and batch.observation()["mask"][1].any()


def test_late_harm_disqualifies_clean_and_deadline():
    e = simple(auto=True, horizon=1)
    projectile(e)
    _, _, term, truncated, m = step(e)
    assert not term and truncated and m["total_loss"].item() == 7 and e.harm.item() == 0


def test_no_hidden_future_or_numeric_id():
    e = simple()
    projectile(e, delta=-100000, dx=13000)
    obs = e.observation()
    e.engine.shots[0, 0, 0] = 591023
    e.engine.shots[0, 0, 1] = 9000
    e.engine.shots[0, 0, 6] = 88
    e.engine.keeper[:, :, 3] = 66
    e.engine.clock += 37
    obs2 = e.observation()
    for k in obs:
        assert torch.equal(obs[k], obs2[k])


def test_tracker_reuse_and_loss():
    s = dict(
        frame=0,
        enemyIds=[82],
        enemyNames=["ForestKeeper"],
        events=[dict(kind="fire", src=82, shot=11)],
        orbs=[dict(src=82, id=11, x=0.0, y=2.0, vx=0.1, vy=0, w=0, h=0)],
        footX=0.0,
        footY=0.0,
        halfWidth=0.268,
        bodyHeight=0.854,
    )
    t = Tracker(1)
    t.observe(s)
    t.observe(s | dict(frame=1, orbs=[], events=[]))
    t.observe(s | dict(frame=2, events=[]))
    t.observe(s | dict(frame=3))
    assert t.stats["reappeared"] == 1 and t.stats["reused"] == 1 and t.old[82, 11]["birth"] == 3
    t.observe(
        s
        | dict(frame=4, enemyIds=[], enemyNames=[], events=[], orbs=[s["orbs"][0] | dict(vx=None)])
    )
    assert t.stats["unknown_velocity"] == t.stats["owner_missing"] == 1
    with pytest.raises(OverflowError):
        t.observe(s | dict(frame=5, orbs=s["orbs"] + [s["orbs"][0] | dict(id=12)]))


def test_one_to_one_absolute_matching():
    dt, miss, fp = pair_events([(3, 1), (5, 1), (10, -1)], [(4, 1), (7, -1)])
    assert dt == [1] and miss == 2 and fp == 1
    assert pair_events([(2, 1)], [(4, -1)]) == ([], 1, 1)


@pytest.mark.parametrize("arm", ARMS)
def test_numpy_and_torch_public_modes(arm):
    cases = [room(t, "calibrated") for t in read(OUT / "exam-order.json")[:10]]
    batch = setup(cases, "cpu")
    env = VolleyGym(batch, "cpu")
    player = SkulAgent53(arm, "cpu")
    actors_gpu = branch("cpu")
    for _ in range(8):
        env.engine.shots[:, 0] = torch.tensor([42, 11, 0, 110000, 12990, -7500, 31, 1])
        env.engine.shots[:, 0, 2] = (env.engine.s[:, L.X] - 67) * 100 - 105000
        a = player(env.observation())
        b = policy(env, torch.full_like(a, ARMS.index(arm)), actors_gpu)
        assert torch.equal(a, b)
        env.advance(a)


def test_masked_channel_exact_fallback():
    e = simple()
    projectile(e, delta=100000, dx=-10300)
    x = e.observation()
    a = SkulAgent53("all", "cpu")
    assert torch.equal(a(x), SkulAgent53("masked", "cpu")(x))
    p = SkulAgent53("neural", "cpu")
    x["mask"].zero_()
    assert torch.equal(a(x), p(x))


@pytest.mark.skipif(
    not torch.cuda.is_available() or not LIB.exists(), reason="Rust and CUDA required"
)
def test_cross_backend_interleaved_encounters():
    cases = [room(q, "calibrated") for q in read(OUT / "exam-order.json")[:30]]
    envs = [
        Volley(setup(cases, d, b), d, b)
        for d, b in [("cuda", "warp"), ("cpu", "rust"), ("cpu", "warp")]
    ]
    ran = torch.Generator().manual_seed(534)
    for j in range(88):
        cmd = torch.randint(9, (len(cases),), generator=ran)
        stats = [e.advance(cmd.to(e.device)) for e in envs]
        for env, m in zip(envs[1:], stats[1:]):
            for x, y in zip(envs[0].engine.save(), env.engine.save()):
                assert torch.equal(x.cpu(), y)
            for k in ("log", "projectiles", "loss", "keeper_loss", "total_loss", "clean", "won"):
                assert torch.equal(stats[0][-1][k].cpu(), m[-1][k])
            torch.testing.assert_close(stats[0][0].cpu(), m[0])


@pytest.mark.parametrize("mode", ["rule_hold", "neural_hold"])
def test_measured_cancellation_windows(mode):
    """Reapply the torch policy to the same causal features used online."""
    from common53 import stream
    from threat53 import Tracker
    from skulgym.mob import CODES

    model = SkulAgent53(mode, "cpu")
    observations = []
    risks = []
    expected = []
    for r in read(OUT / "coast/session.json")["trials"]:
        if r["arm"] != mode:
            continue
        tracker = Tracker()
        foot = None
        vx = 0
        span = 0
        for item in stream(OUT / "coast" / r["file"]):
            if "state" in item:
                state = item["state"]
                tracker.observe(state)
                if item["kind"] == "frame":
                    dt += state["dt"]
                    span += 1
                    if span == 4:
                        vx = (state["footX"] - foot) / dt
            if item["kind"] == "decision":
                p, _ = tracker.inputs(state, vx)
                risks.append(p)
                observations.append(item["obs"])
                expected.append(CODES.index(item["code"]))
                span = 0
                foot = state["footX"]
                dt = 0.0
    x = torch.tensor(observations)
    p = torch.tensor(np.asarray(risks))
    out = model(dict(urgent=x, melee=x, projectiles=p, mask=p[:, :, 0].bool()))
    assert torch.equal(out, torch.tensor(expected))
