"""Validation-set selection, original inputs, ground truth and frozen model audit."""

from pathlib import Path
import zipfile
import numpy as np
import torch
from common51 import (
    CFG,
    OLD,
    OUT,
    ROOT,
    read,
    rows,
    verify,
    sha,
    write,
    validate,
    verify_low,
    csvout,
    csvread,
    keyhash,
)
from batch51 import validation_bank, high_actor, Batch, statistics, rank
from policy51 import HYSTERESIS
from seal51 import select, schedule
from design51 import verify_partition, screen
from teacher51 import decisions
from stress51 import assign


def check_sources():
    spec = verify()
    validate(read(OUT / "pressure-lock.json")["files"])
    old = read(OUT / "v5-snapshot.json")
    validate(old)
    print(len(old), "V5 artifacts unchanged.")
    for phase in ("first", "final", "cold"):
        validate(read(OLD / f"{phase}-lock.json")["files"])
    for t in csvread(OLD / "results/raw-index.csv"):
        assert sha(OLD / t["stage"] / t["file"]) == t["sha256"]
    with zipfile.ZipFile(OUT / "SkulGym-V5-review.zip") as z:
        for f in ("live_audit.csv", "priority_pairs.csv", "swap_probe.csv", "switch_probe.csv"):
            assert z.read(f) == (OUT / "review" / f).read_bytes()
    programs, order = schedule()
    assert programs == read(CFG / "programs.json") and order == read(OUT / "order.json")
    assert assign(read(OUT / "pressure-programs.json")) == read(OUT / "pressure-order.json")
    assert spec["low"] == sha(OLD / "model/actor.npz")
    return spec


def preparation(folder):
    details = []
    for stage in ("stability", "rooms"):
        sess = read(OUT / stage / "session.json")
        assert all(
            sess[k] for k in ("matched", "removed", "save_unchanged", "isolated", "game_exited")
        )
        assert sess["plan_sha"] == sha(CFG / (stage + ".json"))
        for q in sess["trials"]:
            p = OUT / stage / q["file"]
            assert sha(p) == q["sha256"]
            tape = rows(p)
            s = tape[-1]["s"]
            a = tape[0]["s"]["enemyIds"][:2]
            hp = [
                s["enemies"][13 * s["enemyIds"].index(i) + 4] if i in s["enemyIds"] else None
                for i in a
            ]
            ok = (
                len(hp) == 2
                and all(hp)
                and s["hp"] == 100
                and not s["taken"]
                and s["grounded"]
                and not s["blocked"]
            )
            if stage == "stability":
                assert ok
            details.append(
                dict(
                    stage=stage,
                    name=q["name"],
                    file=q["file"],
                    sha256=q["sha256"],
                    seed=q["seed"],
                    map=s["map"],
                    hp=s["hp"],
                    actors=hp,
                    eligible=bool(ok) if stage == "stability" else None,
                )
            )
    csvout(folder / "preparation.csv", details)
    return details


def model_checks(folder, device):
    selected = select()
    assert selected == read(OUT / "selection.json")
    val = Batch(validation_bank(device), device=device)
    for name, expect in selected["validation"].items():
        result = statistics(val.play(name))
        # Integers including elapsed time are exact. Device reductions round
        # the redundant float32 mean by a final ULP.
        assert all(
            (abs(v - expect[k]) <= 2e-5 if k == "mean" else v == expect[k])
            for k, v in result.items()
        ), (name, result, expect)
    for r in selected["all"]:
        name = r["name"]
        d = OUT / "train" / name
        high = high_actor(d / "agent.pt", device)
        actual = statistics(
            val.play(high, HYSTERESIS if r["mode"] == "hysteresis" else 0.0, r["mode"] == "opening")
        )
        for k, v in actual.items():
            assert abs(r["validation"][k] - v) < 0.0001, (name, k, r["validation"][k], v)
        with np.load(d / "actor.npz", allow_pickle=False) as z:
            for i, j in enumerate((0, 2, 4)):
                for param, key in (("weight", "w"), ("bias", "b")):
                    assert np.array_equal(
                        z[key + str(i)], getattr(high.scorer[j], param).detach().cpu().numpy()
                    )
        ck = torch.load(d / f"step-{r['best']:03d}.pt", map_location="cpu", weights_only=True)
        assert all(torch.equal(v.cpu(), ck["net"][k]) for k, v in high.state_dict().items())
    for mode, r in selected["selected"].items():
        assert sha(OUT / "model" / (mode + ".npz")) == sha(OUT / "train" / r["name"] / "actor.npz")
    with np.load(OUT / "teacher/examples.npz") as z:
        v = torch.from_numpy(z["outcomes"])
        keep, swap, tie, _, _ = decisions(v)
        assert np.array_equal(swap.long().numpy(), z["label"])
        assert not (keep & swap).any()
        right = z["weight"] >= 1
        assert np.array_equal((keep | swap).numpy(), right)
    print("Verified deployment and 9 selector checkpoints against the same validation pool.")


def teacher_check(folder, device):
    """Restore a deterministic stratified sample from every search time. Full generation is a separate mode."""
    from teacher51 import branch

    index = csvread(OUT / "teacher/branches.csv")
    results = []
    with np.load(OUT / "teacher/states.npz") as mem, np.load(OUT / "teacher/examples.npz") as ref:
        fields = {k: mem[k] for k in mem.files}
        expected = ref["outcomes"]
        expected_keys = ref["low_classes"]
        for tick in sorted({int(t["tick"]) for t in index}):
            ids = np.array([int(t["index"]) for t in index if int(t["tick"]) == tick])
            chosen = ids[np.linspace(0, len(ids) - 1, min(48, len(ids)), dtype=int)]
            ix = (5 * chosen[:, None] + np.arange(5)).flatten()
            bank = tuple(torch.as_tensor(fields[k][ix], device=device) for k in ("s", "w", "slot"))
            r = Batch(bank, n=len(ix) * 2, device=device)
            state = dict(
                arena=bank,
                rng=r.env.g.get_state(),
                history={
                    k[8:]: torch.as_tensor(v[ix], device=device)
                    for k, v in fields.items()
                    if k.startswith("history_")
                },
            )
            observed, keys = branch(r, state, len(chosen))
            np.testing.assert_array_equal(expected[chosen], observed.cpu().numpy())
            np.testing.assert_array_equal(expected_keys[chosen], keys.cpu().numpy())
            results.append(dict(tick=tick, matched=len(chosen), branches=len(chosen) * 10))
    csvout(folder / "snapshots.csv", results)
    print("restored", sum(q["branches"] for q in results), "teacher continuations")
