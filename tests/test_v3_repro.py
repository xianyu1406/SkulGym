"""Regression gates written against V2, before any changes to either kernel."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest
import torch

from skulgym import Rules, SkulGym
from skulgym import layout as L

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration"))
from controls import shared_real, shared_sim  # noqa:E402


@pytest.mark.parametrize("repeat", [1, 4, 7])
def test_stride(repeat):
    e = SkulGym(1, "cpu", config=replace(Rules.load(ROOT / "configs/v2/flat.json"), repeat=repeat))
    origin = e.state.clone()
    e.step(torch.tensor([2]))
    vals, mask = shared_sim(e.state, origin, origin)
    assert mask.all()
    assert float(vals[0, 2]) == pytest.approx(float(vals[0, 0]) * 60 / repeat, abs=1e-5)


def test_left_turn_retained():
    e = SkulGym(1, "cpu", config=Rules.load(ROOT / "configs/v2/flat.json"))
    for key in [0] * 4 + [1] * 8 + [5] + [0] * 11 + [3]:
        e.step(torch.tensor([key]))
    assert int(e.state[0, L.FACE]) == 1


@pytest.mark.parametrize("repeat", [1, 4, 7])
@pytest.mark.parametrize("button", [2, 5, 8])
def test_window_parity(repeat, button):
    import numpy as np
    from controls import SharedWindow

    c = replace(Rules.load(ROOT / "configs/v2/flat.json"), repeat=repeat)
    frame = SkulGym(1, "cpu", config=replace(c, repeat=1), reuse_buffers=True)
    env = SkulGym(1, "cpu", config=c, reuse_buffers=True)
    w = SharedWindow(env)

    def sample():
        s = frame.state[0]
        return dict(
            frame=int(s[L.T]),
            footX=int(s[L.X]) * 0.001,
            footY=int(s[L.Y]) * 0.001,
            dt=1 / 60,
            hasCollider=True,
            facing=int(s[L.FACE]),
            grounded=int(s[L.GROUND]),
        )

    rows = [sample()]
    for j in range(6):
        a = button if j == 0 else 2
        env.step(torch.tensor([a]))
        for i in range(repeat):
            frame.step(torch.tensor([a if i == 0 else (a % 3 if a < 6 else 0)]))
            rows.append(sample())
        real, valid = shared_real(rows, np.arange(0, len(rows), repeat))
        sim, m = w.read()
        np.testing.assert_allclose(sim[0], real[-1], atol=2e-5)
        np.testing.assert_array_equal(m[0], valid[-1])


def test_early_terminal_masks_and_reuse():
    from controls import SharedWindow

    e = SkulGym(
        2,
        "cpu",
        config=replace(Rules.load(ROOT / "configs/v2/flat.json"), repeat=4, horizon=6),
        reuse_buffers=True,
    )
    w = SharedWindow(e)
    e.step(torch.tensor([2, 2]))
    w.read()
    e.reset(env_ids=[1])
    w.reset([1])
    _, _, t, u, info = e.step(torch.tensor([2, 2]))
    x, v = w.terminal(info, t, u)
    assert info["physics_steps"].tolist() == [2, 4] and v[0].all() and not v[1].any()
    assert float(x[0, 2]) == pytest.approx(5.01, abs=0.0001)
    x, v = w.read()
    assert x[0, 0] == 0 and not v[0, 2] and v[1, 2]
    e.reset(seed=100)
    x, v = w.read()
    assert not v[:, 2:4].any() and not x[:, :4].any()
    x, v = shared_sim(e.state, e.state, e.state)
    assert not v[:, 2].any()


def test_slow_zero_and_gap():
    from controls import SharedWindow

    e = SkulGym(1, "cpu", config=replace(Rules.load(ROOT / "configs/v2/flat.json"), repeat=4))
    w = SharedWindow(e)
    e.step(torch.tensor([2]))
    slow = [
        dict(
            frame=i,
            footX=float(i * 0.333 / 4),
            footY=0,
            hasCollider=True,
            dt=dt,
            facing=1,
            grounded=1,
        )
        for i, dt in enumerate((0, 0.01, 0, 0.01, 0.02))
    ]
    a, m = shared_real(slow, [0, 4])
    b, n = w.read(elapsed_dt=0.04)
    torch.testing.assert_close(b[0], torch.tensor(a[1], dtype=torch.float32))
    assert n[0].tolist() == m[1].tolist()
    assert not shared_real([slow[0], slow[-1]])[1][1, 2]
    assert not shared_real(slow)[1][2, 2]
    e.step(torch.tensor([2]))
    assert not w.read(elapsed_dt=0)[1][0, 2]
