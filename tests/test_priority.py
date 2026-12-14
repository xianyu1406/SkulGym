"""V5.1 action boundaries, slot symmetry and credit separate from the physical engine."""

import sys
from pathlib import Path
import numpy as np
import pytest
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration/v51"))
from common51 import OUT, CFG, read, verify, verify_low
from policy51 import pair_features as live_pair, alternate, decision, policies, scores
from score51 import score, next_damage
from teacher51 import decisions
from skulgym.priority.env import Priority, alternatives, pair_features
from skulgym.priority.network import Selector
from skulgym.twin.core import CODES, LIB
from skulgym.duel.signals import expand, inference

sys.path.pop(0)


def test_lock_and_frozen_actor():
    assert read(OUT / "freeze.json")["order"] == 564
    verify()
    net = verify_low()
    assert net["w0"].shape == (96, 80) and not net["w0"][:, 72:].any()
    assert [expand(k, 4) for k in CODES] == [
        [k] + [0 if k in (6, 7, 8) else k % 3] * 3 for k in CODES
    ]


def test_history_is_permuted_without_changing_world():
    e = Priority([dict(keys=[2] * 29)], 4, device="cpu", auto=False)
    e.step(torch.tensor([0, 2, 3, 1]))
    before = e.obs.clone()
    s = e.engine.s.clone()
    w = e.engine.w.clone()
    old = e.engine.slots.clone()
    clock = e.time.clone()
    flag = torch.tensor([True, False, True, False])
    assert torch.equal(e.choose(flag), flag)
    assert torch.equal(e.obs[flag], alternatives(before[flag]))
    assert torch.equal(e.obs[~flag], before[~flag])
    assert torch.equal(e.engine.s, s) and torch.equal(e.engine.w, w) and torch.equal(e.time, clock)
    assert torch.equal(e.engine.slots, old ^ flag.int())
    assert not e.choose(flag).any()
    assert torch.equal(e.engine.slots, old ^ flag.int())


def test_shared_scores_equivariant_by_physical_entity():
    nets = policies()
    x = np.load(OUT / "teacher/examples.npz")["obs"][:160, 0, :].copy()
    a = torch.from_numpy(x)
    for opening in (False, True):
        value = pair_features(a, torch.full((len(x),), opening), torch.ones(len(x)))
        expected = np.stack([live_pair(r, opening, 1) for r in x])
        np.testing.assert_allclose(value.numpy(), expected, atol=2e-6)
    for row in x:
        # At opening either entity may be presented first. Exact ties use the physical near convention.
        y = alternate(row)
        np.testing.assert_allclose(alternate(y), row, atol=1e-6)
        for name in ("active", "opening"):
            u = scores(nets[name], live_pair(row, True, 0))
            v = scores(nets[name], live_pair(y, True, 0))
            np.testing.assert_allclose(u, v[::-1], atol=1e-6)
            if abs(u[0] - u[1]) > 0.0001:
                assert int(u.argmax()) == 1 - int(v.argmax())
    # In combat the incumbent remains attached to its ID, independent of the sensor array order.
    from score5 import ordered

    for incumbent in (0, 1):
        objects = [{"id": 311}, {"id": 72}]
        assert ordered({"objects": objects}, incumbent) == ordered(
            {"objects": objects[::-1]}, 1 - incumbent
        )


def test_missing_actor_and_no_switch_on_tie():
    net = policies()
    z = np.zeros(80, dtype=np.float32)
    z[12] = 1
    for p in ("near", "far", "low_hp", "nearest_live", "active", "opening", "warning"):
        assert not decision(z, p, net, True, 0)["swap"]
    z[24] = 1
    for p in ("low_hp", "nearest_live", "warning", "active", "opening"):
        assert not decision(z, p, net, True, 0)["swap"]
    z[18] = 1
    z[19] = 0.92
    z[22] = 1
    z[20] = 1
    assert decision(z, "active", net | dict(margin=100), False, 1)["threshold"] == 0


def test_branch_restore_and_partial_reset():
    e = Priority([dict(keys=[2] * 46)], 3, "cpu", auto=False)
    e.step(torch.tensor([0, 1, 2]))
    e.choose(torch.tensor([True, True, False]))
    snap = e.save()
    one = e.step(torch.tensor([4, 3, 0]))[-1]["log"].clone()
    x = e.obs.clone()
    e.load(snap)
    two = e.step(torch.tensor([4, 3, 0]))[-1]["log"]
    assert torch.equal(one, two) and torch.equal(x, e.obs)
    e.reset(mask=torch.tensor([True, False, False]))
    assert not e.obs[0, 36:72].any() and e.switches.tolist() == [0, 1, 0]
    assert torch.equal(x[1:], e.obs[1:])


def test_active_death_and_simultaneous_credit():
    def row(before=0, after=0, kills=0, dealt=(0, 0)):
        return dict(
            actors=[dict(hp=5, wind=True, hit=x) for x in dealt],
            dealt=dealt,
            before=before,
            after=after,
            kills=kills,
            hp=100,
            foreign=[],
            loss=0,
            contacts=[],
            enemy_casts=[],
            cmd=0,
            cast=int(any(dealt)),
            any_hit=any(dealt),
        )

    def record(t, prior, chosen):
        return dict(
            t=t,
            prior=prior,
            selected=chosen,
            swap=prior != chosen,
            active=t > 0 and prior != chosen,
            available=[True, True],
            choices=[1, 2],
            changes_key=True,
        )

    ds = [record(0, 0, 0), record(4, 0, 1)]
    frames = [row() for _ in range(4)] + [row(1, 0, 2, (1, 5)), row(0, 0, 1, (4, 0))]
    q = score(0, frames, ds)
    assert q["active"] == 1 and q["forced"] == 1 and q["multi"] == 1
    assert q["first"] == 5 and q["next_hit"] == 6 and q["clean"]
    assert next_damage(ds, frames)[4]["next_multi"]
    q = score(1, [row(1, 1, 3, (5, 5))], [record(0, 0, 1)])
    assert q["multi"] == 1 and not q["active"] and not q["forced"]
    broken = frames.copy()
    broken[2] = row(1, 1)
    with pytest.raises(AssertionError):
        score(0, broken, ds)


@pytest.mark.skipif(not torch.cuda.is_available() or not LIB.exists(), reason="CUDA and Rust")
def test_random_switching_parity():
    starts = [dict(keys=[2] * k) for k in (24, 32, 45, 52)]
    a = Priority(starts, 530, device="cuda", auto=False)
    b = Priority(starts, 530, device="cpu", backend="rust", auto=False)
    idx = torch.arange(530) % 4
    a.reset(idx.cuda())
    b.reset(idx)
    gen = torch.Generator().manual_seed(129)
    for step in range(96):
        flip = torch.rand(530, generator=gen) < 0.5
        act = torch.randint(9, (530,), generator=gen)
        assert torch.equal(a.choose(flip.cuda()).cpu(), b.choose(flip))
        torch.testing.assert_close(a.obs.cpu(), b.obs)
        y = a.step(act.cuda())
        z = b.step(act)
        assert torch.equal(y[-1]["log"].cpu(), z[-1]["log"])
        assert torch.equal(a.engine.s.cpu(), b.engine.s) and torch.equal(
            a.engine.w.cpu(), b.engine.w
        )
        assert torch.equal(a.switches.cpu(), b.switches)


@pytest.mark.parametrize("mode", ["active", "opening"])
def test_priority_actor_against_live_controller(mode):
    from skulgym.priority.agent import SkulAgent51

    net = policies()
    player = SkulAgent51(ROOT, device="cpu", mode=mode)
    assert all(not p.requires_grad for p in player.parameters())
    tasks = read(CFG / "val.json")[:10]
    e = Priority(tasks, len(tasks), device="cpu", auto=False)
    e.reset(torch.arange(len(tasks)))
    for j in range(35):
        x = e.obs.numpy().copy()
        valid = e.available().numpy().copy()
        old = e.engine.slots.clone()
        results = [decision(row, mode, net, j == 0, int(e.age[i])) for i, row in enumerate(x)]
        keys, sw, logits = player.select(e)
        assert all((not valid[i]) or int(keys[i]) == c["category"] for i, c in enumerate(results))
        assert all(
            (not valid[i]) or bool(sw[i]) == (j > 0 and c["swap"]) for i, c in enumerate(results)
        )
        assert torch.equal(
            e.engine.slots,
            old
            ^ torch.tensor([int(ok and q["swap"]) for ok, q in zip(valid, results, strict=True)]),
        )
        np.testing.assert_allclose(logits.numpy(), [q["values"] for q in results], atol=1e-5)
        e.step(keys)


def test_assignment_fair():
    from collections import Counter
    from common51 import POLICIES

    order = read(OUT / "order.json")
    allocated = Counter((t["name"], t["rep"], t["policy"]) for t in order if t["cohort"] == "blind")
    assert len(allocated) == 20 * 3 * len(POLICIES) and set(allocated.values()) == {1}
    assert all(t["limit"] - t["lead"] == 720 for t in order if t["cohort"] != "idle")
    assert len({r["hash"] for r in read(CFG / "blind.json")}) == 20


def test_stability_excludes_ambiguous():

    x = torch.zeros(4, 5, 2, 8, dtype=torch.long)
    x[0, :, 0, 4] = 24
    x[1, 0, 1, 2] = 7
    x[1, :, 0, 4] = 50
    x[2, :, 1, 4] = 50
    keep, swap, tie, _, _ = decisions(x)
    assert keep.tolist() == [False, False, True, False]
    assert swap.tolist() == [True, False, False, False]
    assert tie.tolist() == [False, False, False, True]
