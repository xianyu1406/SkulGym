"""Invariants for masked entities, cross-backend replay and same-tick settlement."""

import sys
from pathlib import Path

import pytest
import torch
import numpy as np

from skulgym.mob import Engine, prepare, CODES
from skulgym.mob.core import L, LIB
from skulgym.mob.env import Mob
from skulgym.mob.network import SetActor, baseline, decide

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration/v52"))
from pilot52 import Pilot, networks, pack
from score52 import bind, damage, world
from common52 import OUT, read

sys.path.pop(0)


def stage(n=3, **kw):
    return dict(actors=[dict(id=i + 1, x=300 + 300 * i, face=-1, **kw) for i in range(n)])


def one(n=3, **kw):
    return Mob([stage(n, **kw)], n=1, device="cpu", capacity=n, auto=False)


@pytest.mark.parametrize("n", [1, 2, 3, 4, 8])
def test_masked_physics_and_actor_permutation(n):
    q = stage(n)
    b = prepare([q, q | dict(actors=q["actors"][::-1])], "cpu", capacity=n + 1)
    env = Mob(n=2, device="cpu", bank=b, auto=False)
    env.reset(torch.arange(2))
    # RNG is not an actor feature. Canonical identities survive reordering.
    assert torch.equal(env.observe()[0], env.observe()[1])
    x = env.observe()
    z = SetActor()
    z.load_state_dict(torch.load(OUT / "model/selected.pt", map_location="cpu", weights_only=True))
    v = x.clone()
    v[:, 80:] = x[:, 80:].reshape(2, -1, 28).flip(1).flatten(1)
    torch.testing.assert_close(z(v)[0], z(x)[0], rtol=1e-5, atol=2e-6)
    torch.testing.assert_close(z(x[:, :-28])[0], z(x)[0], rtol=1e-5, atol=2e-6)
    assert torch.equal(z(v)[0].argmax(1), z(x)[0].argmax(1))
    assert not x[:, -28:].any()


def test_overflow_and_binding():
    with pytest.raises(OverflowError):
        prepare([stage(4)], "cpu", capacity=3)
    q = stage()
    q["actors"][2]["id"] = 1
    with pytest.raises(ValueError):
        prepare([q], "cpu")
    q = stage()
    q["actors"][1]["x"] = 9200
    with pytest.raises(ValueError):
        prepare([q], "cpu")


def test_concurrent_priority_and_postmortem_events():
    e = one(3, hp=1, phase=45, instance=1)
    s = e.engine.s
    s[:, L.MODE] = 1
    s[:, L.AGE] = 11
    s[:, L.LEFT] = 25
    s[:, L.LOCK_DIR] = 1
    _, _, term, trunc, m = e.step(torch.tensor([0]))
    assert term.item() and not trunc.item() and m["won"].item() and not m["clean"].item()
    assert (m["log"][0, 0, 28::12] == 1).all() and m["loss"].item() == 21 and m["kills"].item() == 3
    assert e.engine.slots.item() == -1 and m["elapsed"].item() == 1
    after = e.save_state()
    _, r, t, _, m = e.step(torch.tensor([3]))
    assert not r.item() and not t.item() and not m["log"].any()
    assert torch.equal(after["arena"][1], e.engine.w)


def test_force_interior_preserves_history_and_charge():
    e = one(3, hp=2)
    a = e.engine.entities
    a[0, :, 8] += torch.tensor([0, 3000, 3600])
    for k in range(3):
        s = e.engine.s
        a[0, k, 8] = s[0, L.X] + 400
        s[:, L.MODE] = 1
        s[:, L.AGE] = 11
        s[:, L.LEFT] = 25
        s[:, L.LOCK_DIR] = 1
        s[:, L.DCD] = 27
        e.engine.w[:, 0] = 20
        _, _, term, _, m = e.step(torch.tensor([0]))
        assert m["kills"].item() == 1
        assert e.engine.slots.item() == (k + 1 if k < 2 else -1)
        assert term.item() == (k == 2)
        assert e.deaths.item() == k + 1
        assert e.time.item() == (k + 1) * 4 - (3 if k == 2 else 0)
        assert 0 < e.engine.w[0, 0] < 20 and 0 < s[0, L.DCD] < 27
        if k < 2:
            assert m["log"][0, 0, 11:13].tolist() == [k, k + 1]
            assert m["log"][0, :, 1].tolist() == [0, 0, 0, 0]
            assert e.observe()[0, 48] == 1 and e.observe()[0, 49] > 0


def test_lost_actor_still_simulated_and_restored():
    e = one(3, phase=45)
    e.engine.entities[0, 0, 12] = 0
    assert not e.observe()[0, 12] and e.engine.slots.item() == 0
    m = e.advance(torch.tensor([0]))[-1]
    assert m["loss"].item() == 21
    e.engine.entities[0, 0, 12] = 1
    assert e.observe()[0, 12] and e.engine.slots.item() == 0


def test_extra_death_cannot_win():
    q = stage(3, hp=1)
    q["actors"][0]["goal"] = 0
    q["actors"][1]["x"] = 3700
    q["actors"][2]["x"] = 4600
    e = Mob([q], n=1, device="cpu", auto=False)
    s = e.engine.s
    s[:, L.MODE] = 1
    s[:, L.AGE] = 11
    s[:, L.LEFT] = 25
    s[:, L.LOCK_DIR] = 1
    m = e.advance(torch.tensor([0]))[-1]
    assert m["log"][0, 0, 28] and not e.deaths.item() and not e.done.item()


def test_snapshot_replay_partial_reset_and_limits():
    e = Mob([stage(1), stage(2), stage(3)], n=3, device="cpu", horizon=7, auto=True)
    e.reset(torch.arange(3))
    e.advance(torch.tensor([1, 2, 3]))
    st = e.save_state()
    e.reset(torch.tensor([2, 1, 0]), torch.tensor([True, False, False]))
    assert torch.equal(e.engine.s[1:], st["arena"][0][1:])
    assert torch.equal(e.old[1:], st["history"]["old"][1:])
    e.load_state(st)
    a, r, t, u, m = e.step(torch.tensor([1, 2, 3]))
    assert u.all() and not t.any() and (m["elapsed"] == 3).all() and (e.time == 0).all()
    e.load_state(st)
    a2, r2, t2, u2, m2 = e.step(torch.tensor([1, 2, 3]))
    assert torch.equal(a, a2) and torch.equal(r, r2)
    assert torch.equal(t, t2) and torch.equal(u, u2)
    assert m2["age"].tolist() == [7] * 3


def test_bootstrap_id_and_visible_features():
    pilot = Pilot(networks(OUT / "model/selected.npz"), "near", [9, 2, 18])
    raw = dict(
        hp=100,
        face=1,
        mode="",
        progress=0.0,
        dash_ready=True,
        objects=[dict(dx=z, face=-1, action="", progress=0.0, hp=41) for z in (1.0, 2.0, 4.0)],
    )
    first = pilot.act(raw, 0)
    assert first["slot"] == 0
    raw["objects"][0] = None
    pilot.tick(raw, False, [])
    assert pilot.act(raw, 0)["slot"] == 0
    pilot.tick(raw, False, [0])
    assert pilot.slot == 1
    raw["objects"][1]["dx"] = 3
    assert pilot.act(raw, 0)["obs"][50] == 0.5
    with pytest.raises(ValueError):
        Pilot({}, "near", [1, 1, 3])


def test_fresh_encounter_order_and_room():
    ids = [20, 5, 7]
    s = dict(
        enemyIds=ids,
        enemyNames=["Ent"] * 3,
        enemies=sum(([dx, 0] + [0] * 11 for dx in [1, 3, -2]), []),
    )
    assert bind(s) == [20, 7, 5]
    f = dict(cleared=True, enemyCount=0, objectNames=[], objects=[])
    assert world(f)["clear"] is False
    assert world(f | dict(objectNames=["gate"], objects=[0, 0, 1, 1, 0, 1]))["clear"]
    e = dict(src=11, dst=20, move=2, shot=0, amount=10, hp=0, kind="health")
    r = dict(playerId=11, events=[e | dict(kind="prehp", hp=8), e], hp=100, taken=0)
    assert not damage(r, ids, r)["killed"]
    r["events"].append(e | dict(kind="death", dead=True, src=20))
    assert damage(r, ids, r)["killed"] == [0]


@pytest.mark.skipif(
    not LIB.exists() or not torch.cuda.is_available(), reason="requires Rust and CUDA"
)
@pytest.mark.parametrize("cap", [1, 2, 3, 4, 8])
def test_reference_backend_every_tick(cap):
    qs = [stage(i % cap + 1) for i in range(537)]
    engines = [
        Engine(len(qs), d, b, repeat=4, capacity=cap)
        for d, b in (("cpu", "rust"), ("cuda", "warp"), ("cpu", "warp"))
    ]
    for e in engines:
        e.load(prepare(qs, e.device, e.backend, capacity=cap))
    g = torch.Generator().manual_seed(5237)
    for i in range(90):
        cmd = torch.tensor(CODES)[torch.randint(9, (len(qs),), generator=g)]
        budget = torch.randint(1, 5, (len(qs),), generator=g)
        ref = engines[0].tick(cmd, budget)
        for e in engines[1:]:
            assert torch.equal(ref, e.tick(cmd.to(e.device), budget.to(e.device)).cpu())
            for x, y in zip(engines[0].save(), e.save()):
                assert torch.equal(x, y.cpu())
