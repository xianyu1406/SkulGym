"""Outcome gates, timelines, actor identity, parity, early resets and PPO bootstrap."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

from skulgym import layout as L
from skulgym.duel.core import CODES, LIB, Engine
from skulgym.duel.env import Duel
from skulgym.duel.signals import WIDTH, expand, visible

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "calibration/v4"))
from design import partitions  # noqa: E402
from judge import assess, mask_cues  # noqa: E402
from seal4 import verify  # noqa: E402
from calibration.v4.train import advantages  # noqa: E402

sys.path.pop(0)
sys.path.pop(0)


def test_old_regression():
    rows = json.loads((ROOT / "reports-v4/legacy.json").read_text())
    for name, kill, clean in (("ppo", 6, 3), ("rule", 9, 6)):
        chosen = [r for r in rows if r["policy"] == name]
        assert len(chosen) == 9
        assert sum(bool(r["kill"]) for r in chosen) == kill
        assert sum(r["safe"] for r in chosen) == clean
        assert sum(r["cast"] is not None for r in chosen) == 3
        assert not any(r["safe"] and r["cast"] for r in chosen)
    assert all(r["idle_tail"] == 120 and r["health"] == 7 for r in rows[:3])
    assert verify()["repeat"] == 4


@pytest.mark.parametrize("action", CODES)
def test_codes(action):
    expanded = expand(action, 4)
    assert expanded[0] == action
    if 6 <= action <= 8:
        assert expanded[1:] == [0, 0, 0]
    else:
        assert expanded[1:] == [action % 3] * 3


def test_hit_wakes_both():
    e = Engine(2, "cpu", repeat=1)
    for step in range(123):
        key = 2 if step < 20 else 0
        e.tick(torch.tensor([key, 9 if step == 20 else key]))
    assert e.w[0, 0] == 0 and e.w[0, 10] == 0
    assert e.w[1, 0] and e.w[1, 10] and e.s[1, L.HP] < 100
    assert e.s[1, L.BHP] < 41


def test_contact_by_two_sources_same_tick_and_edge():
    e = Engine(5, "cpu", repeat=1)
    e.s[:, L.BX] = e.s[:, L.X] + 600
    e.s[:, L.X2] = e.s[:, L.X] + 600
    for off in (0, 10):
        e.w[:, off] = 1
        e.w[:, off + 2] = 45
        e.w[:, off + 4] = -1
        e.w[:, off + 6] = 7
    e.s[:, L.DASH] = torch.tensor([13, 12, 11, 10, 15])
    e.s[:, L.DASH_FACE] = 1
    e.s[:, L.SAFE] = torch.tensor([2, 1, 0, 0, 4])
    r = e.tick(torch.tensor([0, 0, 0, 0, 9]))[:, 0]
    assert r[:, 17].tolist() == [1] * 5 and r[:, 28].tolist() == [1] * 5
    assert r[:, 18].tolist() == [1, 1, 0, 0, 0]
    assert r[:, 29].tolist() == [1, 1, 0, 0, 0]
    assert e.s[:, L.HP].tolist() == [100, 100, 86, 86, 86]


def test_exchange_and_partial_reset():
    v, _ = partitions()
    e = Duel(v, 2, "cpu", repeat=4, horizon=14)
    e.reset(torch.tensor([0, 0]))
    s, w = e.engine.s, e.engine.w
    s[0, L.BX] = s[0, L.X] + 720
    s[0, L.BHP] = 1
    s[0, L.MODE] = 1
    s[0, L.AGE] = 11
    s[0, L.LEFT] = 25
    s[0, L.LOCK_DIR] = 1
    w[0, 0] = 1
    w[0, 2] = 45
    w[0, 4] = -1
    _, _, t, u, inf = e.step(torch.zeros(2, dtype=torch.long))
    assert t.tolist() == [True, False] and not u.any()
    assert inf["elapsed"].tolist() == [1, 4] and inf["loss"][0] == 7
    assert not inf["clean"][0] and inf["killed"][0]
    assert inf["terminal"][0, 0] == pytest.approx(0.93) and inf["terminal"][0, 12] == 0
    assert e.time.tolist() == [0, 4] and not e.obs[0, WIDTH:].any() and e.obs[1, WIDTH:].any()
    for _ in range(3):
        _, _, t, u, inf = e.step(torch.tensor([0, 2]))
    assert u.tolist() == [False, True] and inf["elapsed"][1] == 2
    assert inf["terminal"][1, WIDTH:].any() and not e.obs[1, WIDTH:].any()


def test_gae_masks():
    rewards = torch.tensor([[1.0, 0.0], [2.0, 4.0]])
    v = torch.zeros_like(rewards)
    b = torch.full_like(v, 3.0)
    term = torch.tensor([[1.0, 0.0], [0.0, 1.0]])
    trunc = torch.tensor([[0.0, 1.0], [0.0, 0.0]])
    a = advantages(rewards, v, b, term, trunc, 0.9, 0.95)
    torch.testing.assert_close(a, torch.tensor([[1.0, 2.7], [4.7, 4.0]]))


def test_death_disappearance_and_no_contact_not_dodge():
    def row(**kw):
        d = dict(
            actors=[dict(id=7, seq=3, wind=False, cancel=False)],
            deal=0,
            kill=False,
            loss=0,
            contacts=[],
            enemy_casts=[],
            x=0,
            hp=100,
            dash=False,
            cmd=0,
            cast=False,
            any_hit=False,
        )
        d.update(kw)
        return d

    wind = [dict(id=7, seq=3, wind=True, cancel=False)]
    prefix = [row(deal=5), row(actors=wind), row(dash=True, actors=wind, cmd=6)]
    first = row(actors=wind)
    result = assess(row(), [*prefix, row(enemy_casts=[(7, 3)]), row(deal=36, kill=True)], "fresh")
    assert result["clean"] and not result["full"] and not result["active_evade"]
    assert not assess(row(), [row(actors=[])], "A", "unconfirmed")["kill"]
    for actor, nonce in ((7, 4), (9, 3), (7, 3)):
        touch = row(contacts=[(actor, nonce, 0, True, False)], enemy_casts=[(actor, nonce)])
        result = assess(row(), [*prefix, touch, row(deal=36, kill=True)], "fresh")
        assert result["full"] == (actor == 7 and nonce == 3)
    assert not assess(first, [row(kill=True, loss=7)], "ready")["clean"]


@pytest.mark.skipif(not torch.cuda.is_available() or not LIB.exists(), reason="needs CUDA and Rust")
@pytest.mark.parametrize("repeat", [1, 2, 4])
def test_duel_rust_parity_and_replay(repeat):
    a = Engine(521, "cuda", repeat=repeat)
    b = Engine(521, "cpu", "rust", repeat)
    keys = torch.tensor(CODES)[
        torch.randint(9, (190, 521), generator=torch.Generator().manual_seed(104))
    ]
    for j, key in enumerate(keys):
        if j == 90:
            snapshot = a.save()
        f = a.tick(key.cuda())
        g = b.tick(key)
        assert torch.equal(f.cpu(), g)
        assert torch.equal(a.s.cpu(), b.s) and torch.equal(a.w.cpu(), b.w)
    a.load(snapshot)
    for key in keys[90:]:
        a.tick(key.cuda())
    assert torch.equal(a.s.cpu(), b.s) and torch.equal(a.w.cpu(), b.w)


def test_history_recovery_and_cue_ablation():
    v, _ = partitions()
    e = Duel(v, len(v), "cpu", horizon=8)
    e.reset(torch.arange(len(v)))
    actions = torch.zeros(len(v), dtype=torch.long)
    e.step(actions)
    saved = e.save()
    e.step(actions)
    expected = e.obs.clone()
    e.load(saved)
    e.step(actions)
    assert torch.equal(e.obs, expected)
    x = np.ones(2 * WIDTH)
    y = mask_cues(x)
    assert y[11] == y[WIDTH + 11] == 0 and y[14] == y[WIDTH + 14] == 1 and x[11] == 1
    a = visible(dict(mode="", progress=0, hp=100, face=1, dash_ready=True, objects=[None, None]))
    assert not a[12:].any()
