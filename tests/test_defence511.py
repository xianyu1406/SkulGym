"""Safety, clock alignment and a controlled hierarchy in V5.1.1."""

import sys
from pathlib import Path

import numpy as np
import torch
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration/v511"))
from common511 import CFG, OUT, read, verify, keyhash
from control511 import selection, models, alternate, CODES, expand
from defence511 import add_models, adapt
from score5 import Track
from score51 import score
from online41 import History
from policy51 import decision
from skulgym.priority.env import Priority
from skulgym.twin.core import LIB, L

sys.path.pop(0)


def test_gates_preserve_every_opening_and_do_not_swap_silently():
    net = models("timing")
    with np.load(ROOT / "reports-v5.1/teacher/examples.npz", allow_pickle=False) as data:
        batch = data["obs"][:320, 0]
    denied = permitted = 0
    for x in batch:
        ref = decision(x, "active", net, True, 0)
        for arm in ("active", "hold_active", "key_gate"):
            r = selection(x, arm, net, True, 0)
            assert (r["code"], r["swap"]) == (ref["code"], ref["swap"])
        r = selection(x, "key_gate", net, False, 3)
        assert r["swap"] == (r["proposed"] and r["changes_key"])
        denied += r["veto"]
        permitted += r["swap"]
        assert not selection(x, "hold_active", net, False, 3)["swap"]
        assert r["code"] == r["choices"][int(r["swap"])]
    assert denied > 0 and permitted > 0


def test_unavailable_objects_and_reorder():
    net = models("timing")
    x = np.zeros(80, np.float32)
    for arm in ("active", "key_gate", "hold_active", "opening", "nearest_live"):
        assert not selection(x, arm, net, False, 1)["swap"]
    hist = History()
    hist.previous = np.arange(36)
    track = Track([101, 102], 0)
    row = dict(
        player=1,
        events=[],
        world=dict(ids=[303], names=["Ent"]),
        actors=[{}, {}],
        visible=dict(objects=[None, None]),
    )
    for _ in range(4):
        assert track.update(row, hist) is None and track.dead == 0
    assert track.update(row, hist) == "lost_binding"
    assert track.slot == 0 and track.ids == [101, 102]


def test_held_direction_is_not_a_successful_dash():
    e = Priority([dict(keys=[0])], 2, device="cpu", auto=False)
    e.engine.s[:, L.DCD] = 20
    m = e.step(torch.tensor([8, 2]))[-1]
    assert m["log"][0, :, 1].tolist() == [8, 0, 0, 0]
    assert m["log"][1, :, 1].tolist() == [2, 2, 2, 2]
    assert not (m["log"][:, :, 6] == 7).any()
    assert e.engine.s[0, L.X] != e.engine.s[1, L.X]
    assert m["log"][:, 3, 36].tolist() == [16, 16]


def test_manual_does_not_consume_forced_switch():
    e = Priority([dict(keys=[0])], 2, device="cpu", auto=False)
    s = e.engine.s
    s[:, L.X] = 7800
    s[:, L.BX] = 8100
    s[:, L.X2] = 12000
    s[:, L.BHP] = 1
    s[:, L.HP2] = 40
    s[:, L.MODE] = 1
    s[:, L.AGE] = 10
    s[:, L.LEFT] = 20
    s[:, L.FACE] = 1
    s[:, L.LOCK_DIR] = 1
    e.engine.slots.zero_()
    e.choose(torch.zeros(2, dtype=torch.bool))
    _, _, t, u, m = e.step(torch.tensor([2, 1]))
    assert m["switched"].all() and not e.switches.any()
    assert not (t | u).any() and m["elapsed"].tolist() == [4, 4]
    assert e.engine.slots.tolist() == [1, 1]
    assert not e.available().any()


def test_deadline_and_early_loss():
    timings = read(CFG / "timing.json")
    assert len(timings) == 32
    for q in timings:
        ref = next(x for x in timings if x["lead"] == 0 and x["name"] == q["name"])
        assert ref["keys"][: len(q["keys"])] == q["keys"] and keyhash(q["keys"]) == q["hash"]
    assert all(t["limit"] - t["lead"] == 720 for t in read(OUT / "timing-order.json"))

    rec = dict(
        before=0,
        after=0,
        actors=[{}, {}],
        loss=7,
        hp=93,
        enemy_casts=[],
        contacts=[],
        cmd=0,
        cast=0,
        kills=0,
        foreign=[],
        dealt=[0, 0],
    )
    d = dict(
        t=0,
        prior=0,
        selected=0,
        active=False,
        available=[True, True],
        choices=[0, 0],
        changes_key=False,
    )
    r = score(0, [rec], [d], 728, 8)
    assert r["loss"] == r["early_loss"] == 7 and not r["clean"]


def test_ablation_isolation():
    net = add_models(models("exam"), OUT / "model")
    with np.load(OUT / "teacher/demonstrations.npz") as d:
        examples = d["x"][:300]
    for x in examples:
        original = selection(x, "active", net, True, 0)
        high = selection(x, "active", adapt({"arm": "target_ft"}, net), True, 0)
        lower = selection(x, "defence", net, True, 0)
        assert original["choices"] == high["choices"] == lower["choices"]
        assert original["values"] == lower["values"] and original["swap"] == lower["swap"]
        assert not lower["override"] or (lower["eligible"] and lower["code"] < 3)


@pytest.mark.skipif(
    not torch.cuda.is_available() or not LIB.exists(), reason="requires GPU and reference backend"
)
def test_early_inputs_on_both_engines():
    cases = read(CFG / "timing.json")
    a = Priority(cases, len(cases), device="cuda", auto=False)
    b = Priority(cases, len(cases), device="cpu", backend="rust", auto=False)
    idx = torch.arange(len(cases))
    a.reset(idx.cuda())
    b.reset(idx)
    rng = torch.Generator().manual_seed(1151)
    for _ in range(45):
        v = torch.rand(len(cases), generator=rng) > 0.65
        k = torch.randint(9, (len(cases),), generator=rng)
        assert torch.equal(a.choose(v.cuda()).cpu(), b.choose(v))
        m = a.step(k.cuda())[-1]
        p = b.step(k)[-1]
        assert torch.equal(m["log"].cpu(), p["log"])
        assert torch.equal(a.engine.s.cpu(), b.engine.s)
        torch.testing.assert_close(a.obs.cpu(), b.obs)


@pytest.mark.parametrize(
    "mode",
    [
        "active",
        "key_gate",
        "near",
        "nearest_live",
        "hold_active",
        "opening",
        "target_ft",
        "defence",
    ],
)
def test_torch_deployment_agrees(mode):
    from skulgym.agent511 import SkulAgent511

    player = SkulAgent511(ROOT, mode=mode, device="cpu")
    agents = add_models(models("exam"), OUT / "model")
    name = "active" if mode == "target_ft" else mode
    policy = adapt(dict(arm=mode), agents)
    cases = read(CFG / "validation.json")
    e = Priority(cases, len(cases), device="cpu", auto=False)
    e.reset(torch.arange(len(cases)))
    for j in range(12):
        before = e.obs.numpy().copy()
        active = ~e.done.clone()
        decisions = [
            selection(x, name, policy, j == 0, int(e.age[i])) for i, x in enumerate(before)
        ]
        a, extra = player.select(e)
        expected = torch.tensor([d["category"] for d in decisions])
        assert torch.equal(a[active], expected[active])
        env_switch = torch.tensor([bool(j and d["swap"]) for d in decisions])
        assert torch.equal(extra["active"][active], env_switch[active])
        e.step(a)


def test_loss_windows_separate_technical_and_model_drift():
    import ast
    from common511 import csvread

    data = OUT / "results"
    trials = csvread(data / "episodes.csv")
    loss = {
        (r["stage"], r["id"])
        for r in trials
        if r["domain"] == "live" and r["technical"] == "False" and float(r["loss"]) > 0
    }
    windows = csvread(data / "live-windows.csv")
    assert len(windows) == len(loss) == 99
    assert {(r["stage"], r["id"]) for r in windows} == loss
    for r in windows:
        assert 0 < int(r["first"]) - int(r["start"]) <= 16
        assert int(r["start"]) % 4 == 0
        ns, nh, nw = [int(r[k + "_safe"]) for k in ("low", "high", "movement")]
        assert 0 <= nw <= min(81, ns) and 0 <= ns <= 6561 and 0 <= nh <= 16
        assert not nh or ns
        if r["attribution"] == "unmatched":
            assert r["reproduced"] == "False"
        else:
            assert r["reproduced"] == "True" and int(r["replay_loss"]) > 0
            assert abs(int(r["first"]) - int(r["first_sim"])) <= 2
            assert set(ast.literal_eval(r["source"])) & set(ast.literal_eval(r["first_sim_source"]))
            if int(r["same_order_loss"]) == 0:
                assert r["attribution"] == "same_order_safe_in_replay"
            else:
                assert r["attribution"] == ("priority" if nh else "controls" if ns else "late")


def test_v511_assignment_and_export_coverage():
    from common511 import csvread

    data = OUT / "results"
    combined = csvread(data / "differences.csv")
    for phase, count in (("timing", 240), ("exam", 576)):
        subset = csvread(data / (phase + "-differences.csv"))
        assert subset == [r for r in combined if r["stage"] == phase]
        assert [int(r["id"]) for r in subset] == list(range(count))
    for r in csvread(data / "exam-total.csv"):
        assert int(r["n"]) == 72
        assert int(r["valid"]) + int(r["technical"]) == 72
        assert int(r["opportunity_hurt"]) <= int(r["opportunity"]) <= int(r["valid"])
        assert int(r["evade_contact"]) <= int(r["contact"]) <= int(r["survivor_cast"])
