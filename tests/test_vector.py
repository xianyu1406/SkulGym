from dataclasses import replace

import pytest
import torch
from conftest import play

from skulgym import Rules, SkulGym
from skulgym import layout as L
from skulgym.demo import spar
from skulgym.native import LIB
from skulgym.replay import FramePlayer, Recorder, Tape


def test_snapshot_and_reset(arena):
    e = arena(9, spawn_jitter=500, chase_ticks=5, repeat=4, horizon=31)
    initial = e.save_state()
    play(e, 2, 2)
    s = e.save_state()
    play(e, 3)
    after = e.state.clone()
    e.reset(env_ids=[1, 3, 4])
    assert torch.equal(e.state[[0, 2, 5, 6, 7, 8]], after[[0, 2, 5, 6, 7, 8]])
    assert (e.state[[1, 3, 4], L.EP] == 1).all()
    m = torch.arange(9, device=e.device) % 2 == 1
    e.reset(seed=0, env_ids=m)
    assert torch.equal(e.state[m], initial["state"][m])
    e.load_state(s)
    play(e, 3)
    assert torch.equal(after, e.state)
    e.reset(seed=0)
    assert torch.equal(initial["state"], e.state)
    assert torch.unique(e.state[:, L.RNG]).numel() == 9
    e.reset(seed=1)
    assert not torch.equal(initial["state"], e.state)
    with pytest.raises(ValueError):
        e.load_state({**s, "rules": "another version"})


def test_parallel_branches_and_persistent_outputs(arena):
    e = arena(6, spawn_jitter=500, chase_ticks=4, horizon=15, repeat=4)
    play(e, 5, 2)
    snap = e.save_state([1, 3])
    e.load_state(snap, [0, 2])
    obs, r, t, u, info = play(e, 12)
    saved = [x.clone() for x in (obs, r, t, u, *info.values())]
    for _ in range(100):
        e.step(torch.tensor([0, 0, 2, 2, 4, 7], device=e.device))
    assert torch.equal(e.state[0], e.state[1]) and torch.equal(e.state[2], e.state[3])
    assert all(
        torch.equal(x, y) for x, y in zip((obs, r, t, u, *info.values()), saved, strict=True)
    )
    assert torch.equal(snap["state"][:, L.T], torch.full((2,), 8, device=e.device))


def test_record_restore_across_episodes(arena, tmp_path):
    e = arena(9, repeat=4, horizon=41, chase_ticks=2, chase_jitter=2)
    rec = Recorder(e)
    for actions in torch.randint(15, (96, 9), generator=torch.Generator().manual_seed(712)).to(
        e.device
    ):
        rec.step(actions)
    path = tmp_path / "run.npz"
    rec.tape().save(path)
    tape = Tape.load(path)
    tape.verify(device=e.device, backend=e.backend)
    player = FramePlayer(tape, 4)
    while not player.done:
        player.advance()
    assert player.frames == e.state[4, L.TOTAL]
    player.rewind()
    assert torch.equal(player.env.state[0], tape.initial[4])
    tape.final[0, L.HP] += 1
    with pytest.raises(ValueError, match="diverged"):
        tape.verify()


def test_legal_fuzz_and_invariants(arena):
    e = arena(
        67, chase_ticks=12, chase_jitter=6, spawn_jitter=300, repeat=4, boss_speed=62, horizon=500
    )
    c = e.config
    gen = torch.Generator().manual_seed(1234)
    checks = []
    for scores in torch.rand((260, 67, 15), generator=gen).to(e.device):
        a = scores.masked_fill(~e.action_mask, -1).argmax(-1)
        obs, r, t, u, info = e.step(a)
        s = e.state
        checks.append(
            torch.stack(
                [
                    torch.isfinite(obs).all(),
                    torch.isfinite(r).all(),
                    ~info["rejected"].any(),
                    (~t | ~u).all(),
                    info["action_mask"][:, 0].all(),
                    ((s[:, L.X] >= c.player_half) & (s[:, L.X] <= c.width - c.player_half)).all(),
                    ((s[:, L.Y] >= 0) & (s[:, L.Y] <= c.height - c.player_h)).all(),
                    ((s[:, L.HP] > 0) & (s[:, L.BHP] > 0) & (s[:, L.TIMER] > 0)).all(),
                    ((s[:, L.JUMPS] >= 0) & (s[:, L.JUMPS] <= 2)).all(),
                    ((s[:, L.T] >= 0) & (s[:, L.T] < c.horizon)).all(),
                    (s[:, L.SHOTS + 4 :: L.STRIDE] >= 0).all(),
                    (info["final_observation"][~(t | u)] == 0).all(),
                ]
            )
        )
    assert torch.stack(checks).all()
    assert e.state[:, L.EP].min() >= 2


@pytest.mark.skipif(
    not torch.cuda.is_available() or not LIB.exists(), reason="requires CUDA + Rust"
)
@pytest.mark.parametrize("repeat,threads", [(1, 1), (4, 8), (7, 12)])
def test_cuda_rust_exact(repeat, threads):
    c = Rules(
        repeat=repeat,
        horizon=367,
        spawn_jitter=900,
        player_hp=45,
        shot_count=8,
        chase_ticks=10,
        skill_cd=73,
        atk_wind=0,
        swipe_live=7,
        shot_speed=340,
    )
    n = 521
    g = SkulGym(n, device="cuda", seed=134, config=c, reuse_buffers=True)
    r = SkulGym(
        n, device="cpu", backend="rust", threads=threads, seed=134, config=c, reuse_buffers=True
    )
    for i, actions in enumerate(
        torch.randint(-1, 17, (420, n), generator=torch.Generator().manual_seed(42))
    ):
        if i in (60, 211):
            g.reset(env_ids=[0, 2, n - 1])
            r.reset(env_ids=[0, 2, n - 1])
        g.step(actions.cuda())
        r.step(actions)
        for attr in ("state", "_out", "_flags", "_metrics"):
            assert torch.equal(getattr(g, attr).cpu(), getattr(r, attr)), (repeat, i, attr)


def test_boss_can_be_defeated():
    e = SkulGym(24, "cpu", reuse_buffers=True)
    wins = 0
    for _ in range(250):
        *_, info = e.step(spar(e))
        wins += int(info["won"].sum())
        assert not info["rejected"].any()
    assert wins > 0


def test_bad_inputs_and_public_shapes():
    with pytest.raises(ValueError):
        Rules(shot_count=10)
    with pytest.raises(ValueError):
        Rules(spawn_jitter=6000)
    with pytest.raises(ValueError):
        Rules(dash_safe=60)
    with pytest.raises(ValueError):
        Rules(horizon=0)
    with pytest.raises(ValueError):
        SkulGym(0)
    e = SkulGym(2, "cpu")
    with pytest.raises(ValueError):
        e.step(torch.zeros(2))
    with pytest.raises(ValueError):
        e.step(torch.zeros(2, 1, dtype=torch.long))
    with pytest.raises(ValueError):
        e.reset(seed=-1)
    with pytest.raises(ValueError):
        e.reset(env_ids=torch.ones(5, dtype=torch.bool))
    assert e.obs.shape == (2, 65) and e.action_mask.shape == (2, 15)
    assert e.obs.dtype == torch.float32 and e.action_mask.dtype == torch.bool
    e2 = SkulGym(2, "cpu", config=replace(e.config, gravity=20))
    with pytest.raises(ValueError):
        e2.load_state(e.save_state())


@pytest.mark.skipif(not torch.cuda.is_available(), reason="requires CUDA")
def test_pytorch_stream_and_graph():
    stream = torch.cuda.Stream()
    with torch.cuda.stream(stream):
        e = SkulGym(256, device="cuda", reuse_buffers=True)
        a = torch.full((256,), 2, device="cuda", dtype=torch.int64)
        play(e, 2, 3)
        before = e.save_state()
        g = torch.cuda.CUDAGraph()
        with torch.cuda.graph(g, stream=stream):
            e.step(a)
        g.replay()
        expected = e.state.clone()
        e.load_state(before)
        e.step(a)
        assert torch.equal(expected, e.state)
        assert e.state[0, L.T] == 16
    with pytest.raises(RuntimeError, match="stream"):
        e.step(a)
