"""End-to-end invariants of the V3 batched ABI and event stream."""

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import torch

from skulgym import Rules, SkulGym
from skulgym import layout as L
from skulgym.combat import GROUPS, encode, hold, policy
from skulgym.native import LIB
from skulgym.replay import FramePlayer, Recorder, Tape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration/v3"))
sys.path.insert(0, str(ROOT / "calibration"))
from controls import SharedWindow  # noqa:E402
from keys import buttons, wire  # noqa:E402


def rules(profile="entry", **kw):
    return replace(Rules.load(ROOT / "configs/v3" / (profile + ".json")), **kw)


def step(e, a=0):
    return e.step(torch.full((e.num_envs,), a, device=e.device, dtype=torch.int64))


def test_codes():
    assert len(set(GROUPS)) == 32
    for key in range(96):
        assert wire(key) == (GROUPS[key // 3] << 4) | (key % 3)
        assert len(buttons(key)) == 16
        assert hold(key) == (0 if wire(key) & 32 else key % 3)
    assert encode(1, recall=True) == 17 and encode(-1, attack=True) == 10
    assert encode(0, throw=True) == 12


@pytest.mark.parametrize("gap,when", [(7, 0), (8, 25), (23, 25), (24, 25), (30, 31), (36, 0)])
def test_combo_buffer(gap, when):
    e = SkulGym(1, "cpu", config=rules())
    second = []
    for i in range(1, 43):
        _, _, _, _, info = step(e, 9 if i in (1, gap + 1) else 0)
        if info["events"][0, 0] == 2:
            second.append(i)
    assert second == ([when] if when else [])


def test_multi_target_and_crit_endpoint():
    e = SkulGym(2, "cpu", config=rules("targets", crit_permille=1000))
    c = e.config
    e.state[:, L.BX] = c.spawn_x + c.boss_half + c.a_front + torch.arange(2)
    e.state[:, L.X2] = c.spawn_x - 500
    for j in range(12):
        *_, info = step(e, 9 if j == 0 else 0)
        if j < 11:
            assert not info["dealt"].any()
    assert info["events"][:, 2].tolist() == [3, 2]
    assert info["events"][:, 6].tolist() == [3, 2]
    assert info["dealt"].tolist() == [c.a_damage * 4, c.a_damage * 2]
    assert not step(e)[4]["dealt"].any()


def test_independent_head_timers():
    e = SkulGym(1, "cpu", config=rules())
    assert not e.action_mask[0, 15]
    for j in range(1, 13):
        step(e, 12 if j == 1 else 15 if j == 12 else 0)
        if j == 2:
            assert not e.action_mask[0, 15]
        if j == 3:
            assert e.action_mask[0, 15] and e.state[0, L.HEAD] > 0
        if j == 11:
            old = int(e.state[0, L.HEAD_X])
    assert e.state[0, L.X] == old and e.state[0, L.SCD] == 0 and e.state[0, L.CD2] == 179
    for j in range(13, 193):
        step(e, 12 if j == 49 else 0)
        if j == 191:
            assert not e.action_mask[0, 15]
    assert e.action_mask[0, 15]


def test_avoid_contact_and_noncontact():
    e = SkulGym(3, "cpu", config=rules())
    c = e.config
    e.state[:, L.ARROW_X] = c.spawn_x + c.bolt_speed
    e.state[:, L.ARROW_D] = -1
    e.state[:, L.ARROW_T] = 2
    e.state[:, L.ARROW_Y] = torch.tensor([500, 500, 3000])
    *_, info = e.step(torch.tensor([0, 6, 6]))
    assert info["taken"].tolist() == [c.bolt_damage, 0, 0]
    assert info["events"][:, 9].tolist() == [2, 2, 0]
    assert info["events"][:, 5].tolist() == [0, 2, 0]


def test_same_tick_terminal_snapshot():
    e = SkulGym(1, "cpu", config=rules("targets", targets=1, boss_hp=1, player_hp=1))
    e.state[0, L.BX] = e.state[0, L.X] + 1000
    for j in range(11):
        step(e, 9 if j == 0 else 0)
    e.state[0, L.ARROW_X] = e.state[0, L.X]
    e.state[0, L.ARROW_T] = 1
    s = e.save_state()
    o, r, t, u, info = step(e)
    assert t[0] and not u[0] and info["won"][0]
    assert info["dealt"][0] == 1 and info["taken"][0] == 1
    assert info["final_observation"][0, L.HP - L.T] == 0
    assert o[0, L.HP - L.T] == 1
    e.load_state(s)
    assert step(e)[1][0] == r[0]


@pytest.mark.parametrize("profile", ["entry", "targets", "ent", "archer"])
@pytest.mark.parametrize("repeat", [1, 4])
@pytest.mark.skipif(
    not torch.cuda.is_available() or not LIB.exists(), reason="CUDA and Rust required"
)
def test_cross_backend(profile, repeat, tmp_path):
    c = rules(profile, repeat=repeat, horizon=79)
    g = SkulGym(517, "cuda", config=c, reuse_buffers=True)
    h = SkulGym(517, "cpu", backend="rust", config=c, reuse_buffers=True)
    w = SharedWindow(g)
    rec = Recorder(g)
    for x in torch.randint(-1, 97, (171, 517), generator=torch.Generator().manual_seed(1337)):
        rec.step(x.cuda())
        h.step(x)
        obs, mask = policy(g, w)
        assert obs.shape == mask.shape == (517, 20)
        assert g.action_mask.shape == (517, 96)
        for name in ("state", "_metrics", "_flags", "_out"):
            assert torch.equal(getattr(g, name).cpu(), getattr(h, name)), name
    path = tmp_path / "row.npz"
    rec.tape().select(55).save(path)
    tape = Tape.load(path)
    tape.verify("cpu", "rust")
    p = FramePlayer(tape)
    while not p.done:
        p.advance()
    assert torch.equal(p.env.state[0], h.state[55])


def test_live_policy_has_missing_mask():
    import gzip
    import json

    from policy import live_policy

    with gzip.open(ROOT / "reports-v3/blind/035-ent29.jsonl.gz", "rt") as stream:
        samples = [json.loads(s)["s"] for s in stream]
    x, m = live_policy(samples, indices=[0, 4, 8, 12])
    assert x.shape == m.shape == (4, 20)
    assert not m[0, 2:4].any() and not m[:, 11:13].any()
    assert np.isfinite(x).all()
    assert x[1, 2] == pytest.approx(5.0, abs=0.001)


def test_frozen_experiment_and_legacy_sources():
    from data import digest, read
    from freeze import verify

    checkpoint = verify()
    assert checkpoint["frozen"] < read(ROOT / "reports-v3/blind/session.json")["start"]
    old = read(ROOT / "reports-v3/v2-manifest.json")
    for path, value in old.items():
        if (
            path.startswith(("configs/v2/", "reports/", "reports-v2/"))
            or path == "configs/arena.json"
        ):
            assert digest(ROOT / path) == value


def test_v3_tapes():
    for name, k in [("ent", 156), ("archer", 64), ("entry", 243)]:
        t = Tape.load(ROOT / f"reports-v3/final/{name}.npz").select(k)
        t.verify()
