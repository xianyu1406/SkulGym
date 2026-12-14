"""Selection, independent trial state, geometry and action semantics."""

import sys
from pathlib import Path
import torch, numpy as np, pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration/v54"))
from common54 import *
from controls54 import expand54, frozen_expand
from parameters54 import exact_start
from units54 import sim_units
from evaluate54 import owned
from training54 import batch, samples, Runner, CMA, encode, decode
from skulgym.tactics.utility import manual, score, choose_np
from skulgym.tactics.arena import Ground, load_actor, opponents
from skulgym.tactics.core import LIB
from skulgym.tactics.terrain import Course, LIB as FLIGHT
from skulgym import layout as L
from navigation54 import jump_cost, LocalGraph
from evidence54 import receipt, exit_state
from pilot54 import Board, weights
from screen54 import roster
from cap54 import Bounded
from threat53 import actors

sys.path.remove(str(ROOT / "calibration/v54"))


def test_legacy_mask_and_edges():
    assert [wire54(i) for i in range(12)] == [0, 1, 2, 16, 17, 18, 32, 33, 34, 64, 65, 66]
    assert expand54(4) == [4, 1, 1, 1] and expand54(8) == [8, 0, 0, 0]
    assert expand54(11) == [11, 2, 2, 2] and [wire54(i) for i in expand54(96)] == [24, 8, 8, 8]
    assert wire54(98) == 2048
    with pytest.raises(ValueError):
        wire54(99)
    with pytest.raises(ValueError):
        expand54(0, 5)


def table():
    return np.array(
        [
            [1.2, 0, 4, -1, 5, 45, 0.4, 2, -1, 0, 1, 0.47, 0, 1],
            [6.0, 0, 21, -1, 24, 60, 0.5, 3, -1, 0, 1, 0.98, 0, 1],
            [3, 5, 100, -1, 0, 96, 1.0, 4, 360, 0.9, 0, 0.85, 0, 0.2],
        ],
        np.float32,
    )


def test_utility_masks_and_hysteresis():
    x = table()
    player = np.array([1.0, 0, 0, 1], np.float32)
    theta = manual()
    assert choose_np(x, player, 0, 3, theta, "near")[0] == 0
    assert choose_np(x, player, 0, 2, theta, "ranged")[0] == 1
    theta[10] = 100
    # A high, immediately preventable threat bypasses the hold margin.
    assert choose_np(x, player, 1, 1, theta, "manual")[0] == 0
    x[0, 4] = 0
    assert choose_np(x, player, 1, 1, theta, "manual")[0] == 1
    x[:, 10] = 0
    assert choose_np(x, player, 1, 2, theta, "manual")[0] == -1
    x[1, 10] = 1
    assert choose_np(x, player, 0, 2, theta, "near")[0] == 1


def test_monotone_bounded_and_too_late():
    x = table()
    player = np.array([[1.0, 0, 0, 0]], np.float32)
    curr = np.zeros((1, 3), bool)

    def values():
        v, terms, eta, warn = score(x[None], player, curr, manual()[None])
        assert terms.min() >= 0 and terms.max() <= 1 and v[0, 2] < -100
        return terms[0]

    a = values()
    x[0, 4] = 44
    b = values()
    assert b[0, 2] == 0 and a[0, 2] > 0
    x[0, 2] = 40
    c = values()
    assert c[0, 3] < a[0, 3] and c[0, 6] > a[0, 6]
    x[0, 8] = 110
    assert values()[0, 5] > a[0, 5]


def test_cpu_torch_same_units():
    a = table()[None]
    p = np.array([[1, 33, 4, 0]], np.float32)
    v = np.array([[False, True, False]])
    raw = score(a, p, v, manual()[None])
    ref = score(*(torch.tensor(z) for z in (a, p, v, manual()[None])), torch)
    for left, right in zip(raw, ref):
        np.testing.assert_allclose(left, right.numpy(), atol=1.0e-5)


def test_cma_resume():
    rng = np.random.default_rng(531)
    c = CMA(encode(manual()))
    z = c.draw(rng, 24)
    c.adapt(z)
    assert np.linalg.eigvalsh(c.C).min() > 0
    assert np.allclose(decode(exact_start(manual())), manual())
    reference = manual().copy()
    reference[13] = 0.964
    np.testing.assert_allclose(decode(encode(manual())), reference, atol=1e-6)
    assert [wire54(i) for i in frozen_expand(96)] == [24, 34, 34, 34]
    for q in z:
        assert np.isclose(decode(q)[:9].sum(), 1) and np.min(decode(q)) >= 0


def test_cross_height_not_teleporting():
    assert jump_cost(4.3)[1] == 2 and jump_cost(5.1) is None
    q = next(stream(OUT / "probe/0003.jsonl.gz"))["state"]
    goal = next(a for a in entities(q) if a["kind"] == "ForestKeeper")
    g = LocalGraph()
    g.sample(q, 0)
    path = g.plan(goal)
    assert path["cost"] > 60 and path["move"] == "double"
    assert g.navigate(q, 0, goal, path)[0] in (1, 2)


def test_two_priorities_change_keys_during_same_frame():
    raw = list(stream(OUT / "probe/0000.jsonl.gz"))
    s = raw[76]["state"]
    ids = roster(raw[0]["state"], "mixed")
    controls = [
        Board(ids, mode, weights(), manual(), "mixed", "B").act(s, 0) for mode in ("near", "ranged")
    ]
    assert controls[0]["slot"] != controls[1]["slot"] and controls[0]["code"] != controls[1]["code"]
    assert controls[1]["slot"] == ids[2]


def test_death_is_not_loss_of_visibility():
    row = dict(src=1, dst=2, kind="health", shot=0, move=22, hp=0, amount=8, clip="AttackA")
    s = dict(playerId=1, events=[row | dict(kind="prehp", hp=7), row], hp=75, taken=25)
    assert receipt(s, s, {})["deaths"] == []
    s["events"].append(row | dict(kind="death", src=2, dead=True))
    assert receipt(s, s, {})["deaths"] == [2]


def test_transient_empty_not_exit():
    s = dict(x=0, y=0, objectNames=["gate"], objects=[2, 0, 1, 0, 0, 1], enemyCount=0, cleared=True)
    assert not exit_state(s)["signal"]
    assert exit_state(s | dict(objects=[2, 0, 1, 1, 0, 1]))["signal"]
    assert not exit_state(s | dict(enemyCount=2, objects=[2, 0, 1, 1, 0, 1]))["signal"]


def test_terminal_and_independent_restore():
    b = batch(samples(8817, 6, 2), "cpu")
    env = Ground(b, device="cpu", horizon=7, auto=False)
    env.advance(torch.tensor([1, 2, 4] * 4))
    snap = env.save_state()
    env._reset(torch.arange(12), torch.arange(12) == 0)
    assert not env.time[0] and (env.time[1:] == 4).all()
    env.load_state(snap)
    r, t, u, m = env.advance(torch.zeros(12, dtype=torch.long))
    assert u.all() and not t.any() and (m["elapsed"] == 3).all()
    trace = m["log"].clone()
    env.load_state(snap)
    assert torch.equal(trace, env.advance(torch.zeros(12, dtype=torch.long))[3]["log"])


def test_arrow_survives_caster():
    c = samples(5218, 1, 1)[0]
    c["actors"][2].update(x=4300, phase=60, wind=60, delay=0, face=-1)
    e = Ground(batch([c], "cpu"), device="cpu", repeat=1)
    e.advance(torch.tensor([0]))
    q = e.engine.entities[0, 2]
    assert q[25] > 0
    before = int(q[23])
    q[9] = 0
    e.advance(torch.tensor([0]))
    assert q[23] == before - 283 and q[25] > 0


@pytest.mark.skipif(
    not LIB.is_file() or not torch.cuda.is_available(), reason="requires Rust and CUDA"
)
def test_batched_backend_consistency():
    stages = samples(541200, 300, 2)
    envs = [
        Ground(batch(stages, dev, b), device=dev, backend=b)
        for dev, b in (("cpu", "rust"), ("cpu", "warp"), ("cuda", "warp"))
    ]
    g = torch.Generator().manual_seed(541)
    for _ in range(100):
        a = torch.randint(0, 9, (600,), generator=g)
        res = [e.advance(a.to(e.device)) for e in envs]
        for e, r in zip(envs[1:], res[1:]):
            torch.testing.assert_close(res[0][0], r[0].cpu())
            assert torch.equal(res[0][-1]["log"], r[-1]["log"].cpu())
            for base, u in zip(envs[0].engine.save(), e.engine.save()):
                assert torch.equal(base, u.cpu())


@pytest.mark.skipif(
    not FLIGHT.exists() or not torch.cuda.is_available(), reason="requires Rust and CUDA"
)
def test_empty_solid_and_platform():
    tiles = [
        [[14000, 17000, 3000, 2]],
        [[14000, 17000, 3000, 2]],
        [[9000, 16000, 3000, 1]],
        [[9000, 16000, 3000, 1]],
    ]
    sims = [
        Course(tiles, dev, b) for dev, b in (("cpu", "rust"), ("cpu", "warp"), ("cuda", "warp"))
    ]
    peak = 0
    for tick in range(110):
        a = torch.tensor(
            [
                2,
                5 if tick in (0, 20) else 2 if tick < 47 else 0,
                3 if tick in (0, 20) else 96 if tick == 72 else 0,
                3 if tick in (0, 20) else 8 if tick == 32 else 0,
            ]
        )
        for s in sims:
            s.tick(a.to(s.s.device))
        peak = max(peak, sims[0].s[2, L.Y].item())
        for s in sims[1:]:
            assert torch.equal(sims[0].s, s.s.cpu())
        if tick == 65:
            assert sims[0].s[2, L.Y] == 3000
    x = sims[0].s
    assert x[0, L.X] < 14000 and x[1, L.Y] == 3000 and x[1, L.X] >= 14000
    assert 4670 <= peak <= 4800 and x[2, L.Y] == 0


def test_conversion_and_batch_ownership():
    pos = torch.tensor([1633, -1855, -1555, -1645], dtype=torch.int32)
    baseline = pos / 1000
    with sim_units("cpu"):
        actual = pos / 1000
        assert not (actual[0] + 0.067 <= 1.70)
        assert actual[1].abs() > 1.855
        if torch.cuda.is_available():
            assert torch.equal(actual, (pos.cuda() / 1000).cpu())
            x = torch.rand(270, 4, 4, generator=torch.Generator().manual_seed(54119))
            assert torch.equal(x.sum(2), x.cuda().sum(2).cpu())
    assert torch.equal(baseline, pos / 1000)
    # A repeated batch must not turn all earlier policies into the last one.
    reused = torch.ones((3, 4))
    saved = owned(reused.numpy())
    reused.zero_()
    assert np.array_equal(saved, np.ones((3, 4)))
