import sys
from pathlib import Path

import numpy as np
import pytest
import torch

from skulgym.twin.core import CODES, L, LIB, Engine
from skulgym.twin.env import Twin, reindex

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/v5"))
from shared5 import History, switch_history
from score5 import Track, score, callbacks

sys.path.pop(0)


def test_history_swaps_complete_objects():
    x = torch.arange(72).reshape(2, 36).float()
    y = reindex(x, torch.tensor([True, False]))
    assert torch.equal(x[1], y[1])
    assert np.array_equal(y[0], switch_history(x[0].numpy()))
    assert torch.equal(y[0, :12], x[0, :12])
    assert torch.equal(y[0, 12:24], x[0, 24:36])


def mock_frame(ids=(11, 22), events=None):
    return dict(
        world={"ids": list(ids), "names": ["Ent"] * len(ids)},
        player=1,
        events=events or [],
        visible=dict(objects=[{} if v in ids else None for v in (11, 22)]),
        actors=[dict(hp=2, wind=False), dict(hp=2, wind=False)],
    )


def evidence(who, killer=1):
    e = dict(src=killer, dst=who, move=9, shot=0, amount=4, tag="Basic")
    return [
        e | dict(kind="prehp", hp=3),
        e | dict(kind="health", hp=0),
        e | dict(src=who, kind="death", dead=True),
    ]


def test_reorder_vanish_and_replacement():
    t = Track([11, 22], 0)
    h = History()
    assert t.update(mock_frame((22, 11)), h) is None
    for _ in range(4):
        assert t.update(mock_frame((22, 33)), h) is None
    assert t.slot == 0 and t.dead == 0
    t.update(mock_frame((11, 22)), h)
    for _ in range(4):
        assert t.update(mock_frame((22, 33)), h) is None
    assert t.update(mock_frame((22, 33)), h) == "lost_binding"
    assert t.ids == [11, 22] and not t.dead


@pytest.mark.parametrize("kills,expected,slot", [((11,), 1, 1), ((22,), 2, 0), ((11, 22), 3, 0)])
def test_priorities(kills, expected, slot):
    h = History()
    h.previous = np.arange(36)
    t = Track([11, 22], 0)
    r = mock_frame(events=[ev for k in kills for ev in evidence(k)])
    assert t.update(r, h) is None
    assert t.slot == slot and t.dead == expected and r["kills"] == expected
    assert h.previous[12] == (24 if slot else 12)


def test_no_credit_for_other_source():
    t = Track([11, 22], 0)
    assert t.update(mock_frame(events=evidence(11, 55)), History()) == "unattributed"
    assert t.dead == 0
    r = mock_frame(events=evidence(11)[:-1])
    assert callbacks(r, [11, 22])["unverified"] == 1


def test_damage_across_switch_and_exchange():
    def frame(slot, after, kills, x, hp):
        return dict(
            before=slot,
            after=after,
            kills=kills,
            loss=x,
            hp=hp,
            foreign=[dict(loss=x, source=44)],
            dealt=[4 if kills & 1 else 0, 4 if kills & 2 else 0],
            actors=[dict(hit=0, hp=0, wind=False), dict(hit=0, hp=5, wind=True)],
            enemy_casts=[],
            cast=1,
            any_hit=True,
        )

    a = [frame(0, 1, 1, 6, 94), frame(1, 1, 0, 7, 87), frame(1, 1, 2, 6, 81)]
    m = score(0, a, 720)
    assert (m["kill"], m["clean"], m["loss"], m["after_switch"], m["external"]) == (
        True,
        False,
        19,
        13,
        19,
    )
    assert m["hit_delay"] == 2 and m["switch_remain"] == 5 and m["exchange"]
    a[-1]["hp"] = 0
    assert not score(0, a, 720)["kill"]
    assert score(0, a[:1], 1)["status"] == "timeout"


def primed(env):
    s = env.engine.s
    s[:, L.X] = 7900
    s[:, L.BX] = 8100
    s[:, L.X2] = 12100
    s[:, L.BHP] = 1
    s[:, L.HP2] = 38
    s[:, L.MODE] = 1
    s[:, L.AGE] = 10
    s[:, L.LEFT] = 20
    s[:, L.LOCK_DIR] = 1
    s[:, L.FACE] = 1
    env.engine.slots.zero_()
    env.original.zero_()
    env.obs[:, :36] = torch.arange(36)
    return s


def test_switch_inside_four_frames_does_not_reset():
    e = Twin([dict(keys=[0])], 3, "cpu", repeat=4, auto=True)
    s = primed(e)
    s[1, L.X2] = 8101
    s[1, L.HP2] = 1
    e.limits[2] = 2
    _, _, term, trunc, m = e.step(torch.tensor([2, 2, 2]))
    assert m["deaths"].tolist() == [1, 3, 1]
    assert term.tolist() == [False, True, False] and trunc.tolist() == [False, False, True]
    assert m["elapsed"].tolist() == [4, 2, 2] and m["terminal_hp"][1].tolist() == [100, 0, 0]
    assert e.time.tolist() == [4, 0, 0] and e.engine.slots[0] == 1
    assert m["log"][0, :, 1].tolist() == [2, 2, 2, 2]
    assert m["log"][0, :, 33].tolist() == [0, 0, 1, 1]
    assert m["terminal"][0, 48] == 24 and not e.obs[1:, 36:72].any()
    saved = e.save()
    e.step(torch.tensor([4, 3, 7]))
    result = e.obs.clone()
    e.load(saved)
    e.step(torch.tensor([4, 3, 7]))
    assert torch.equal(e.obs, result)


@pytest.mark.skipif(not torch.cuda.is_available() or not LIB.exists(), reason="CUDA and Rust")
@pytest.mark.parametrize("repeat", [1, 2, 4])
def test_cuda_rust(repeat):
    a = Engine(520, "cuda", repeat=repeat)
    b = Engine(520, "cpu", "rust", repeat)
    keys = torch.tensor(CODES)[
        torch.randint(9, (194, 520), generator=torch.Generator().manual_seed(511))
    ]
    for x in keys:
        assert torch.equal(a.tick(x.cuda()).cpu(), b.tick(x))
        assert torch.equal(a.slots.cpu(), b.slots)
        assert torch.equal(a.s.cpu(), b.s) and torch.equal(a.w.cpu(), b.w)


@pytest.mark.skipif(not torch.cuda.is_available(), reason="requires CUDA")
def test_fast_path_and_sealed_transition():
    from skulgym.twin.graph import FastTwin
    from calibration.v4.train import FastStep

    with torch.cuda.stream(torch.cuda.Stream()):
        a = Twin([dict(keys=[2] * 28)], 16, "cuda", auto=False)
        b = FastTwin([], 16, "cuda", bank=a.bank, auto=False)
        run = FastStep(b, True)
        primed(a)
        primed(b)
        for i in range(64):
            action = (torch.arange(16, device="cuda") + i) % 9
            x, r, t, u, m = a.step(action)
            y, p, v, w, n = run(action)
            for k in m:
                assert torch.equal(m[k], n[k]), k
            assert all(torch.equal(i, j) for i, j in ((x, y), (r, p), (t, v), (u, w)))


def test_no_room_credit_for_empty_sensor():
    from score5 import world

    s = dict(
        objects=[],
        objectNames=[],
        enemyCount=0,
        enemyIds=[],
        enemyNames=[],
        map="05(Clone)",
        room=1,
        stage=0,
        node=1,
        path=1,
        cleared=False,
        outcome="",
    )
    assert not world(s)["room_confirmed"]
    s.update(objects=[1, 1, 1, 1, 0, 1], objectNames=["Gate"], cleared=True)
    assert world(s)["room_confirmed"]
    assert not world(s | dict(enemyCount=9))["room_confirmed"]
