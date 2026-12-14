"""Offline checks of the original task, participation, training and bounded candidates."""

import zipfile, json
from pathlib import Path
import torch
import numpy as np
from common511 import CFG, OUT, V51, ROOT, read, sha, csvread, write, csvout, verify, validate
from exam_plan import schedule
from plan511 import program
from design511 import verify_split
from train511 import movement, validate as measure, val_bank, init, Batch, SEED
from branch511 import replay_review, classify
from batch51 import high_actor
from teach511 import teach


def sources(out):
    check = read(OUT / "v51-snapshot.json")
    validate(check)
    print("verified previous files", len(check))
    for phase in ("exam", "timing"):
        lock = verify(phase)
        cases, plan = program("timing") if phase == "timing" else schedule()
        assert read(CFG / (phase + ".json")) == cases and plan == read(
            OUT / (phase + "-order.json")
        )
        assert len(plan) == lock["n"]
    for f in ("timing-start0", "timing-start1"):
        trial = read(OUT / f / "session.json")
        assert not trial["trials"] and all(
            trial[k] for k in ("game_exited", "removed", "matched", "save_unchanged")
        )
    files = []
    with zipfile.ZipFile(OUT / "SkulGym-V5.1-review.zip") as z:
        for name in z.namelist():
            if not name.endswith(".csv"):
                continue
            p = OUT / "review" / name
            assert z.read(name) == p.read_bytes()
            files.append(dict(file=name, rows=len(csvread(p)), sha256=sha(p)))
    csvout(out / "review-audit.csv", files)
    verify_split(out)
    print("all seals and splits match", flush=True)


def verify_checkpoints(folder, device):
    manifest = read(OUT / "model/selection.json")
    records = csvread(OUT / "training/checkpoints.csv")
    assert len(records) == 8
    for r in records:
        assert sha(OUT / r["file"]) == r["sha256"]
    lo, hi = init(device)
    validation = Batch(val_bank(device), device=device)
    from batch51 import rank

    stats = []
    for mode, expected in manifest["baseline"].items():
        scores = measure(None, mode, validation, lo, hi)
        for key, value in scores.items():
            assert abs(value - expected[key]) < 1e-4, (key, value, expected[key])
        stats.append(dict(arm=mode, update=0, **scores))
    for item in manifest["trained"]:
        kind = item["mode"]
        net = (
            movement().to(device)
            if kind == "defence"
            else high_actor(OUT / "model/target_ft.pt", device)
        )
        net.eval()
        checkpoints = []
        for r in records:
            if r["mode"] != kind:
                continue
            snap = torch.load(OUT / r["file"], weights_only=True, map_location="cpu")
            net.load_state_dict(snap["net"])
            scores = measure(net, kind, validation, lo, hi)
            for k, v in scores.items():
                assert abs(v - float(r[k])) < 1e-4, (kind, k, v, r[k])
            checkpoints.append(dict(arm=kind, update=int(r["step"]), **scores))
        best = max(checkpoints, key=rank)
        assert best["update"] == item["update"]
        stats += checkpoints
        ck = torch.load(OUT / "model" / (kind + ".pt"), map_location="cpu", weights_only=True)
        original = torch.load(
            OUT / "training" / kind / f"update-{best['update']:03d}.pt",
            map_location="cpu",
            weights_only=True,
        )
        assert all(torch.equal(t, original["net"][k]) for k, t in ck["net"].items())
        net.load_state_dict(ck["net"])
        layer = net if kind == "defence" else net.scorer
        with np.load(OUT / "model" / (kind + ".npz")) as z:
            for k, j in enumerate((0, 2, 4)):
                for attr, sym in (("weight", "w"), ("bias", "b")):
                    assert np.array_equal(
                        getattr(layer[j], attr).detach().cpu().numpy(), z[f"{sym}{k}"]
                    )
    # elapsed and n are the exact integers; canonicalize only the redundant ratio.
    for q in stats:
        q["mean"] = q["elapsed"] / q["n"]
    csvout(folder / "validation.csv", stats)
    print("verified all eight candidate snapshots", flush=True)


def deep(folder, device):
    if device != "cuda":
        raise RuntimeError("Teacher generation requires CUDA")
    ref = classify(folder, device)
    assert (folder / "failure-classes.csv").read_bytes() == (
        OUT / "results/failure-classes.csv"
    ).read_bytes()
    d = folder / "teacher"
    index = 1
    while d.exists():
        index += 1
        d = folder / f"teacher-{index}"
    teach(d)
    assert read(d / "edits.json") == read(OUT / "teacher/edits.json")
    with (
        np.load(d / "demonstrations.npz") as new,
        np.load(OUT / "teacher/demonstrations.npz") as orig,
    ):
        for k, v in orig.items():
            np.testing.assert_array_equal(v, new[k])
    print("training rollouts and demonstrations reproduced", flush=True)
