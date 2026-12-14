import sys
from pathlib import Path
import pytest
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "calibration/v41"))
from common41 import CFG, OUT, read
from grading import grade, attacks
from batch41 import prepare, paired
from skulgym.duel41.core import Engine, CODES, LIB
from skulgym.duel41.env import Duel

sys.path.pop(0)


def row(seq=9, wind=False, **kw):
    r = dict(
        actors=[dict(id=3, seq=seq, wind=wind, cancel=False)],
        deal=0,
        kill=False,
        loss=0,
        contacts=[],
        enemy_casts=[],
        x=0,
        hp=100,
        dash=False,
        cmd=0,
        cast=0,
        any_hit=False,
    )
    r.update(kw)
    return r


def test_casts_are_events():
    result = attacks([row(cast=k) for k in [0, 1, 2, 0]])
    assert (result["casts"], result["attack_A"], result["attack_B"], result["miss"]) == (2, 1, 1, 2)
    e = dict(src=1, kind="cast", move=123, shot=1, clip="AttackB", dst=0)
    assert attacks([row(player=1, events=[e, e, e | dict(move=124)])])["casts"] == 2


@pytest.mark.parametrize("serial,ok", [(9, True), (10, False)])
def test_interrupted_at_takeover(serial, ok):
    prior = row(wind=True)
    lead = (
        []
        if ok
        else [row(actors=[dict(id=3, seq=9, wind=False, cancel=True)]), row(seq=serial, wind=True)]
    )
    proof = [
        *lead,
        row(seq=serial, wind=True, dash=True, cmd=6),
        row(seq=serial, contacts=[(3, serial, 0, True, False)], enemy_casts=[(3, serial)]),
        row(deal=7, kill=True),
    ]
    result = grade(prior, proof, "ready")
    assert result["clean_counter"] and result["b1"] is ok


def test_split_and_hashes():
    from hashlib import sha256

    arrays = [read(CFG / f"{s}.json") for s in ("train", "validation", "blind")]
    keys = [q["hash"] for part in arrays for q in part]
    assert len(set(keys)) == len(keys)
    for q in sum(arrays, []):
        assert q["hash"] == sha256(bytes(q["keys"])).hexdigest()
    assert len(arrays[2]) == 18


def test_paired_binding_and_charge():
    cases = [dict(keys=[6] + [0] * 29), dict(keys=[6] + [0] * 7 + [8] + [0] * 6)]
    bank = paired(prepare(cases, "cpu"))
    assert bank[2][0] != bank[2][1] and torch.equal(bank[0][0], bank[0][1])
    e = Duel([], 4, device="cpu", bank=bank)
    x = e.reset(torch.arange(4)).clone()
    assert x.shape == (4, 80)
    assert x[0, 14] == x[1, 26]
    assert x[0, 72].item() == pytest.approx(36 / 42)
    assert x[2, 74] == 1
    s = e.save()
    a = torch.tensor([1, 2, 6, 7])
    e.step(a)
    expected = e.obs.clone()
    e.load(s)
    e.step(a)
    assert torch.equal(e.obs, expected)
    e.reset(index=torch.arange(4), mask=torch.tensor([True, False, False, False]))
    assert not e.obs[0, 36:72].any() and torch.equal(e.obs[1:], expected[1:])


@pytest.mark.skipif(
    not torch.cuda.is_available() or not LIB.exists(), reason="build Rust and use CUDA"
)
def test_duel41_random_parity():
    n = 526
    a = Engine(n, "cuda", repeat=4)
    b = Engine(n, "cpu", "rust", 4)
    codes = torch.tensor(CODES)
    for key in codes[torch.randint(9, (86, n), generator=torch.Generator().manual_seed(102))]:
        assert torch.equal(a.tick(key.cuda()).cpu(), b.tick(key))
        assert torch.equal(a.s.cpu(), b.s) and torch.equal(a.w.cpu(), b.w)


def test_dashboard():
    rows = read(OUT / "results/check-audit.json")
    assert rows["v41"]["mae"] < 0.001
    assert rows["v41"]["onset"] == [630, 630]
    assert rows["v41"]["cooldown_max_error"] == 0


def test_actor41_and_terminal_score():
    from skulgym.agent41 import SkulAgent41
    from skulgym.duel.signals import inference
    from batch41 import Runner, loadnet, exact_b1
    from calibration.v4.evaluate import unpack, init
    import numpy as np

    model = OUT / "model"
    net = SkulAgent41(model / "agent.pt", "cpu")
    bank = paired(prepare(read(CFG / "validation.json"), "cpu", 4764))
    game = Runner(bank, "cpu")
    r = game.run(loadnet(model / "agent.pt", "cpu"), False, raw=True)
    x = r["obs"][:, 0]
    with np.load(model / "actor.npz") as w:
        z = x.clone()
        z[:, 72:] = 0
        expected = inference(dict(w), z.numpy()).argmax(1)
    assert np.array_equal(expected, net(x).numpy())
    assert torch.equal(net(x), r["keys"][0])
    good = exact_b1(r["log"], bank) & r["totals"][:, 0].bool()
    for i, log in enumerate(r["log"].numpy()):
        slot = int(bank[2][i])
        q = init(bank[0][i], bank[1][i], slot)
        outcome = grade(q, [unpack(v, slot) for v in log if v[0]], "ready")
        assert outcome["b1"] == bool(good[i])


def test_legacy_correction():
    import csv

    with (OUT / "results/v4-summary.csv").open(encoding="utf-8-sig") as f:
        stats = {r["policy"]: r for r in csv.DictReader(f)}
    assert [
        (int(stats[p]["casts"]), int(stats[p]["miss"]), int(stats[p]["b1"]))
        for p in ("ppo", "guard")
    ] == [(298, 31, 12), (264, 0, 12)]


def test_demo_hash_disjoint():
    hashes = {q["hash"] for q in read(CFG / "train.json")}
    examples = read(OUT / "teacher/search.json")
    assert all(e["hash"] in hashes for e in examples)
    assert all(all(row[0] for row in r["chosen"]) for r in examples if r["accepted"])
    assert sum(e["accepted"] for e in examples) == 503
