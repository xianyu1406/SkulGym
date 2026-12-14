"""First-hit task, transfer adapters, adjudication and freeze invariants."""

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

from skulgym import Rules, SkulGym
from skulgym import layout as L
from skulgym.first_hit.interface import (
    ACTIONS,
    FEATURES,
    Binding,
    LiveWindow,
    expand,
    judge,
    numpy_policy,
)
from skulgym.first_hit.targets import SceneBinding, policy
from skulgym.first_hit.task import FirstHit
from skulgym.native import LIB

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration"))
sys.path.insert(0, str(ROOT / "calibration/v35"))
from controls import SharedWindow  # noqa:E402
from plan import HELD, VALID, make  # noqa:E402
from v3.keys import buttons, wire  # noqa:E402
from v3.policy import live_policy  # noqa:E402


def fake(rows):
    return dict(
        frame=1,
        map="05(Clone)",
        footX=0.0,
        footY=0.0,
        hasCollider=True,
        x=0,
        y=0,
        facing=1,
        grounded=True,
        dt=1 / 60,
        room=1,
        playerId=1,
        hp=100,
        maxHp=100,
        events=[],
        enemyIds=[r[0] for r in rows],
        enemyNames=[r[1] for r in rows],
        enemies=[v for r in rows for v in [r[2], r[3], 0, 0, r[4], 0, 0, 0, 0, 0, 0, 0, 0]],
    )


def test_ids_are_not_order():
    start = fake(
        [(7, "Ent", 1.0, 0, 41), (9, "Ent", 4.0, 0, 41), (12, "CarleonRecruit", 0.5, 0, 10)]
    )
    later = fake([(9, "Ent", 0.2, 0, 41), (7, "Ent", 3.0, 0, 40)])
    dead = fake([(7, "Ent", 2.0, 0, 0), (9, "Ent", 0.7, 0, 40)])
    missing = fake([(9, "Ent", 0.7, 0, 40)])
    changed = fake([(7, "CarleonRecruit", 1.0, 0, 41), (9, "Ent", 0.5, 0, 41)])
    bound = Binding.bind(start)
    assert bound.ids == (7, 9)
    x, m = live_policy([start, later, dead, missing, changed], binding=bound)
    assert x[1, 13] == 3 and x[1, 15] == pytest.approx(0.2)
    assert not m[2:, 13:15].any() and m[2:, 15:17].all()
    assert not Binding.bind(missing, "archer").ids
    assert Binding.bind(start, "mixed").ids[0] == 12
    assert Binding.bind(fake([]), "first").get(start) is None
    assert Binding.bind(fake([(7, "Ent", 1.0, 10, 41), (9, "Ent", 2.0, 0, 41)]), "first").ids == (
        9,
    )


def test_live_062_and_nonleaking_second():
    with gzip.open(ROOT / "reports-v3/blind/062-ranged51.jsonl.gz") as f:
        rows = [json.loads(b)["s"] for b in f]
    x, mask = live_policy(rows)
    assert x[0, 13] == pytest.approx(13.565401, abs=0.00001)
    assert not mask[:, 15:17].any() and mask[0, 13]
    assert rows[0]["hp"] - rows[-1]["hp"] == 13 or rows[-1]["hp"] < 100
    e = SkulGym(1, "cpu", config=Rules.load(ROOT / "configs/v3/archer.json"))
    b = SceneBinding.bind(e)
    w = SharedWindow(e)
    pos, ok = policy(e, w, b)
    assert pos.shape == (1, 20) and torch.equal(
        ok[0, 13:17], torch.tensor([1, 1, 0, 0], dtype=torch.bool)
    )


def test_simulation_keeps_identity_and_masks_dead():
    e = SkulGym(3, "cpu", config=Rules.load(ROOT / "configs/v3/ent.json"))
    e.state[1, L.X] = 11000
    b = SceneBinding.bind(e)
    assert b.slots.tolist() == [[0, 1], [1, 0], [0, 1]]
    w = SharedWindow(e)
    e.state[:, L.X] = 11400
    e.state[1, L.HP2] = 0
    x, valid = policy(e, w, b)
    assert x[0, 13] < 0 and not valid[1, 13] and valid[1, 15]
    e.reset(env_ids=[1])
    m = torch.tensor([False, True, False])
    b.reset(e, m)
    w.reset(m)
    assert b.slots[1].tolist() == [0, 1]


@pytest.mark.parametrize("a", ACTIONS)
def test_key_contract(a):
    assert expand(a) == [a] + [a % 3] * 3
    assert [wire(k) for k in expand(a)] == [a % 3 + (64 if a >= 9 else 0)] + [a % 3] * 3
    assert [buttons(k)[4] for k in expand(a)] == [int(a >= 9), 0, 0, 0]


def hp_pair(src, dst, clip="AttackA", loss=5):
    base = dict(src=src, dst=dst, move=5, shot=0, key="Melee", tag="Basic", clip=clip, amount=0)
    return [base | dict(kind="prehp", hp=41), base | dict(kind="health", hp=41 - loss, amount=loss)]


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        (hp_pair(1, 7), 1),
        (hp_pair(1, 7) + hp_pair(52, 1), 2),
        (hp_pair(52, 1), 3),
        (hp_pair(1, 8), 4),
        (hp_pair(1, 7, loss=0), 0),
        (hp_pair(1, 7, clip="JumpAttack"), 0),
        (hp_pair(1, 7)[1:], 0),
        (hp_pair(1, 8) + hp_pair(1, 7), 1),
    ],
)
def test_strict_event_attribution(events, expected):
    before = fake([(7, "Ent", 1.0, 0, 41)])
    status, _ = judge(before, before | {"events": events}, Binding.bind(before, "first"))
    assert status == expected


def test_history_timeout_early_and_row_reset():
    e = FirstHit([make(0), make(30)], 2, "cpu", trace=True, horizon=6)
    e.reset(torch.tensor([0, 1]))
    x, _, t, u, info = e.step(torch.tensor([2, 1]))
    assert not (t | u).any() and (x[:, 5] == 1).all()
    saved = x.clone()
    e.reset(torch.tensor([1, 0]), torch.tensor([False, True]))
    assert torch.equal(e.input[0], saved[0])
    assert not e.input[1, 8:].any() and not e.input[1, 5]
    x, _, t, u, info = e.step(torch.tensor([2, 2]))
    assert u.tolist() == [True, False] and info["steps"].tolist() == [2, 4]
    assert info["final_observation"][0, 4] == pytest.approx(1.002, abs=0.001)
    assert info["final_observation"][0, 10] == 1 and not x[0, 8:].any()
    assert info["ticks"][0, :, -1].sum() == 2 and x[1, 10] == 1
    terminal = info["final_observation"].clone()
    e.step(torch.tensor([2, 2]))
    assert torch.equal(info["final_observation"], terminal)


def test_first_tick_trade_wrong_and_early_stop():
    e = FirstHit([make(30)], 3, "cpu", trace=True)
    s = e.env.state
    s[:, L.MODE] = 1
    s[:, L.AGE] = 11
    s[:, L.LEFT] = 25
    s[:, L.LOCK_DIR] = 1
    s[1, L.ARROW_X] = s[1, L.X]
    s[1, L.ARROW_T] = 1
    s[1, L.ARROW_Y] = 500
    s[2, L.BX] = s[2, L.X] + 4000
    s[2, L.X2] = s[2, L.X] + 1000
    x, _, t, u, z = e.step(torch.zeros(3, dtype=torch.long))
    assert z["status"].tolist() == [1, 2, 4] and t.all() and not u.any()
    assert z["steps"].tolist() == [1, 1, 1] and not x[:, 8:].any()


def test_true_time_window_and_ability_inputs():
    first = fake([(7, "Ent", 2.0, 0, 41)])
    w = LiveWindow(first)
    assert not w.obs()[5] and len(w.obs()) == len(FEATURES)
    for i in range(4):
        w.advance(first | dict(frame=2 + i, footX=(i + 1) * 0.08325))
    w.finish(2)
    assert w.obs()[4] == pytest.approx(0.999) and w.obs()[10] == 1
    w.advance(first | dict(frame=6, dt=0))
    w.finish(0)
    assert w.obs()[5] == 0


@pytest.mark.skipif(
    not torch.cuda.is_available() or not LIB.exists(), reason="CUDA and Rust required"
)
def test_three_way_timing_and_slot_identity():
    n = 72
    a = FirstHit(HELD, n, "cuda", repeat=4, auto=False, trace=True)
    b = FirstHit(HELD, n, "cpu", backend="rust", repeat=4, auto=False, trace=True)
    c = FirstHit(HELD, n, "cpu", repeat=1, auto=False, trace=True)
    ids = torch.arange(n) % len(HELD)
    for e in (a, b, c):
        e.reset(ids.to(e.device))
    assert 1 in a.slot.tolist()
    commands = torch.randint(6, (24, n), generator=torch.Generator().manual_seed(2341))
    for cmd in commands:
        u = a.step(cmd.cuda())
        v = b.step(cmd)
        for left, right in zip(u[:4], v[:4], strict=True):
            torch.testing.assert_close(left.cpu(), right)
        assert torch.equal(u[4]["ticks"].cpu(), v[4]["ticks"])
        for j in range(4):
            c.step(cmd if j == 0 else cmd % 3)
        assert torch.equal(a.env.state.cpu(), c.env.state)
        assert torch.equal(a.age.cpu(), c.age)


def test_seal_and_design():
    from seal import verify
    from train import training_cases

    assert verify()["actor"]
    assert {s["net"] for s in training_cases()}.isdisjoint(s["net"] for s in HELD + VALID)
    with np.load(ROOT / "reports-v3.5/training/actor.npz") as w:
        x = numpy_policy(w, np.zeros((10, len(FEATURES)), np.float32))
        assert x.shape == (10, 6)


def test_deployed_actor_every_real_decision():
    from skulgym.agent import SkulAgent

    model = SkulAgent.load()
    data = json.loads((ROOT / "reports-v3.5/results/comparison.json").read_text(encoding="utf8"))
    decisions = [t for s in data["records"] if s["policy"] == "ppo" for t in s["live_history"]]
    x = torch.tensor([t["obs"] for t in decisions])
    assert model.act(x).tolist() == [t["code"] for t in decisions]
    torch.testing.assert_close(
        model(x), torch.tensor([t["scores"] for t in decisions]), atol=2e-5, rtol=1e-5
    )
    assert len(decisions) > 0 and x.shape[1] == 14


def test_actor_uses_signed_distance():
    from skulgym.agent import SkulAgent

    model = SkulAgent.load()
    x = torch.zeros(3, 14)
    x[:, 3] = 1
    x[:, 6:8] = 1
    x[:, 0] = torch.tensor([4.75, 1.25, -0.9]) / 4
    x[:, 1] = x[:, 0].abs()
    a = model.act(x).tolist()
    assert a[0] == 2 and a[1] >= 9 and a[2] >= 9
