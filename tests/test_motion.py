import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import torch

from skulgym import Rules, SkulGym
from skulgym import layout as L
from skulgym.native import LIB
from skulgym.replay import FramePlayer, Recorder, Tape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration"))
from controls import buttons16, expand, mask, shared_real, shared_sim  # noqa: E402
from records import step_keys  # noqa: E402

LAB = Rules.load(ROOT / "configs/v2/flat.json")
CPU_RUST = pytest.mark.skipif(not LIB.exists(), reason="needs compiled Rust")


def test_control_protocol():
    assert [mask(i) for i in range(9)] == [0, 1, 2, 16, 17, 18, 32, 33, 34]
    assert all(len(buttons16(i)) == 16 for i in range(9))
    for i in range(9, 15):
        with pytest.raises(ValueError):
            buttons16(i)
    assert expand(5, 4) == [5, 2, 2, 2] and expand(7, 4) == [7, 0, 0, 0]
    assert step_keys([5, 5, 4, 4, 1, 4, 8, 7]) == [5, 2, 1, 1, 1, 4, 8, 1]


def test_history_only_projection():
    data = [
        dict(hasCollider=True, footX=18.0, footY=0.0, dt=1 / 60, grounded=True, facing=1),
        dict(hasCollider=True, footX=18.083, footY=0.0, dt=1 / 60, grounded=True, facing=1),
    ]
    x, v = shared_real(data)
    assert not v[0, 2:4].any()
    e = SkulGym(1, "cpu", config=LAB)
    origin = e.state.clone()
    e.step(torch.tensor([2]))
    y, m = shared_sim(e.state, origin, origin)
    np.testing.assert_allclose(y[0].numpy(), x[1], atol=1e-6)
    assert (m[0].numpy() == v[1]).all()
    missing = [*data, dict(hasCollider=False, facing=None, grounded=None, dt=0)]
    z, valid = shared_real(missing)
    assert np.array_equal(z[:2], x) and not valid[-1].any()


def test_flight_and_recast_boundaries():
    gaps = torch.tensor([2, 24, 25, 65, 66])
    e = SkulGym(5, "cpu", config=LAB)
    assert not e.action_mask[:, 9:].any()
    for frame in range(100):
        a = ((gaps == frame) | (frame == 0)).long() * 6
        e.step(a)
        if frame in gaps:
            j = int((gaps == frame).long().argmax())
            assert bool(e.state[j, L.DASH] == 23) == (frame in (2, 24, 66))
    assert not e.state[:, L.SHOTS :].any()
    e.reset(seed=0)
    for i in range(42):
        e.step(torch.full((5,), 3 if i < 20 else 0))
        assert bool(e.state[0, L.GROUND]) == (i == 41)
    assert e.state[0, L.Y] == 0
    assert e.state[0, L.BHP] == LAB.boss_hp


def test_dash_interruption_and_heading():
    e = SkulGym(2, "cpu", config=LAB)
    e.step(torch.tensor([4, 6]))
    assert e.state[0, L.FACE] == 1 and e.state[0, L.X] < LAB.spawn_x
    e.step(torch.tensor([1, 0]))
    assert e.state[0, L.FACE] == -1
    for _ in range(10):
        e.step(torch.zeros(2, dtype=torch.long))
    prev = e.state[1, L.X].item()
    e.step(torch.tensor([0, 3]))
    assert e.state[1, L.Y] > 0 and e.state[1, L.X] > prev
    assert e.state[1, L.DASH] == 0 and e.state[1, L.TRAIL] == 11


@pytest.mark.parametrize("repeat", [1, 4, 7])
@CPU_RUST
def test_repeat_equivalence_and_native(repeat):
    c = replace(LAB, repeat=repeat, horizon=129)
    n = 515
    e = SkulGym(n, "cuda" if torch.cuda.is_available() else "cpu", config=c, reuse_buffers=True)
    r = SkulGym(n, "cpu", backend="rust", threads=4, config=c, reuse_buffers=True)
    rec = Recorder(e)
    bank = torch.randint(9, (180, n), generator=torch.Generator().manual_seed(1919))
    for actions in bank:
        rec.step(actions.to(e.device))
        r.step(actions)
        for attr in ("state", "_out", "_flags", "_metrics"):
            assert torch.equal(getattr(e, attr).cpu(), getattr(r, attr))
    p = FramePlayer(rec.tape(), 34)
    while not p.done:
        p.advance()
    assert torch.equal(p.env.state.cpu(), e.state[34:35].cpu())


def test_recorded_snapshot_and_v1_rejected():
    import subprocess

    with pytest.raises(ValueError, match="incompatible"):
        Tape.load(ROOT / "reports-v2/movement.npz")
    subprocess.run([sys.executable, str(ROOT / "tools/v2.py"), "--mode", "verify"], check=True)
    with pytest.raises(ValueError, match="incompatible"):
        Tape.load(ROOT / "reports/demo.npz")
    e = SkulGym(2, "cpu", config=LAB)
    e.step(torch.tensor([8, 4]))
    snap = e.save_state()
    a = torch.tensor([0, 1])
    e.step(a)
    expected = e.state.clone()
    e.load_state(snap)
    e.step(a)
    assert torch.equal(e.state, expected)


def test_frozen_split_and_config_validation():
    base = ROOT / "calibration"
    seen = {}
    for p in ("plan.json", "blind.json"):
        for x in json.loads((base / p).read_bytes()):
            key = tuple(x["keys"] + [0] * (128 - len(x["keys"])))
            assert seen.setdefault(key, x["split"]) == x["split"]
    assert len(seen) == 71
    with pytest.raises(ValueError):
        replace(LAB, dash_curve=[1, 1])
    with pytest.raises(ValueError):
        replace(LAB, gravity_sub=999)


def test_measured_protection_and_config():
    from fit import contact

    boundary, damage = contact(ROOT / "reports-v2")
    motion = Rules.load(ROOT / "configs/v2/motion.json")
    assert boundary == motion.dash_safe == 13
    assert damage["contact-air"][13] == 0 and damage["contact-air"][14] == 5
    c = replace(motion, repeat=1, pillar_half=10000, pillar_live=30)
    e = SkulGym(1, "cpu", config=c)
    e.state[0, L.PHASE] = 2
    e.state[0, L.PATTERN] = 2
    e.state[0, L.TARGET] = e.state[0, L.X]
    e.state[0, L.TIMER] = 30
    for frame in range(1, 15):
        *_, info = e.step(torch.tensor([6 if frame == 1 else 0]))
        assert int(info["taken"][0]) == (c.pillar_dmg if frame == 14 else 0)


def test_blind_and_reproduction_contract():
    root = ROOT / "reports-v2"
    s = json.loads((root / "summary.json").read_text())
    assert s["repeat4"]["states_equal_to_repeat1"]
    assert s["meta"]["cuda_rust_equal"]
    assert s["holdout"]["v2"]["events"]["recast_miss"] == 0
    assert s["blind"]["v2"]["errors"]["landing_time"]["max"] == 0
    assert s["blind"]["v2"]["errors"]["landing_x"]["max"] < 0.001
    audit = json.loads((root / "audit.json").read_text())
    assert audit["signals"]["counts"]["frames"] == audit["signals"]["counts"]["applied_matches"]
    assert all(s["matched"] and s["game_exited"] and s["bridge_removed"] for s in audit["sessions"])
