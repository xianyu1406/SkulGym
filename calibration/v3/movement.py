"""Replay the complete archived motion set as a regression cohort, plus new turn probes."""

import sys
from dataclasses import replace

import numpy as np
import torch
from data import CFG, OUT, ROOT, load, stats, write

import skulgym
from skulgym import Rules, SkulGym
from skulgym import layout as L

sys.path.insert(0, str(ROOT / "calibration"))
from controls import shared_real, shared_sim
from records import DATA, step_keys
from records import load as archived


def simulate(c, a, device, backend="warp"):
    e = SkulGym(a.shape[1], device, config=c, reuse_buffers=True, backend=backend)
    buf = [e.state.clone()]
    for x in torch.tensor(a, dtype=torch.long, device=e.device).unbind():
        e.step(x)
        buf.append(e.state.clone())
    return torch.stack(buf).cpu()


def replay(out=OUT, device="cuda"):
    assert skulgym.__file__ and str(ROOT) in skulgym.__file__
    archive = list(archived(DATA / "raw")) + list(archived(DATA / "blind", blind=True))
    c = Rules.load(ROOT / "configs/v2/flat.json")
    a = np.array(
        [step_keys(t.case["keys"]) + [0] * (128 - len(t.case["keys"])) for t in archive],
        dtype=np.int64,
    ).T.copy()
    s = simulate(c, a, device)
    same = None
    if device == "cuda":
        same = torch.equal(s, simulate(c, a, "cpu", "rust"))
        assert same
    report = {"n": len(archive), "cuda_rust": same, "windows": {}}
    for stride in (1, 4):
        ids = [j for j, t in enumerate(archive) if stride == 1 or t.case["repeat4"]]
        stepped = simulate(replace(c, repeat=stride), a[::stride], device)
        exact = torch.equal(stepped[:, ids], s[::stride, ids])
        assert exact
        span = stepped.shape
        v, m = shared_sim(
            stepped[1:].reshape(-1, span[-1]),
            stepped[:1].expand(span[0] - 1, -1, -1).reshape(-1, span[-1]),
            stepped[:-1].reshape(-1, span[-1]),
        )
        v = v.reshape(span[0] - 1, len(archive), 6).numpy()
        m = m.reshape(span[0] - 1, len(archive), 6).numpy()
        diffs = []
        bad = []
        land = []
        count = 0
        for i in ids:
            trace = archive[i]
            ids_t = np.arange(0, len(trace.states), stride)
            real, valid = shared_real(trace.states, ids_t)
            n = len(ids_t) - 1
            count += int((m[:n, i] != valid[1:]).sum())
            error = abs(v[:n, i] - real[1:])
            diffs.append(error)
            mismatch = np.where((error[:, :2] > 0.002).any(1) | (error[:, 4:] != 0).any(1))[0]
            if len(mismatch):
                bad.append([trace.file, int(ids_t[mismatch[0] + 1])])
            r = np.where(np.diff(real[:, 5]) > 0)[0]
            b = np.where(np.diff(stepped[: n + 1, i, L.GROUND].numpy()) > 0)[0]
            if len(r) != len(b):
                bad.append([trace.file, "land count"])
            land.extend((abs(r - b) * stride).tolist() if len(r) == len(b) else [])
        flat = np.concatenate(diffs)
        report["windows"][stride] = {
            "sequences": len(ids),
            "full_boundary_equality": exact,
            "error": {
                k: stats(flat[:, j]) for j, k in enumerate(("x", "y", "vx", "vy", "face", "ground"))
            },
            "mask_diff": count,
            "land": stats(land),
            "first": bad,
        }
    turns = list(load("turn"))
    n = max(len(x.actions) for x in turns)
    a = np.array([t.actions + [0] * (n - len(t.actions)) for t in turns]).T.copy()
    b = simulate(Rules.load(CFG / "entry.json"), a, device)
    checks = []
    for j, t in enumerate(turns):
        trigger = max(i for i, s0 in enumerate(t.states) if s0["pressed"] & (32 | 64))
        dx = t.states[trigger + 1]["x"] - t.states[trigger]["x"]
        sim_dx = int(b[trigger + 1, j, L.X] - b[trigger, j, L.X]) / 1000
        mismatches = [i for i, o in enumerate(t.states) if o["facing"] != b[i, j, L.FACE]]
        checks.append(
            {
                "file": t.file,
                "split": t.split,
                "intent_at_tap": t.states[13]["desired"],
                "face_at_tap": t.states[13]["facing"],
                "trigger": trigger,
                "actual": t.states[trigger]["actionType"],
                "live_dir": t.states[trigger]["facing"],
                "model_dir": int(b[trigger, j, L.FACE]),
                "event": int(b[trigger, j, L.E_BEGIN]),
                "dx": dx,
                "model_dx": sim_dx,
                "face_errors": mismatches,
            }
        )
    report["turns"] = checks
    write(out / "movement.json", report)
    print(
        "movement",
        [
            (k, x["sequences"], len(x["first"]), x["mask_diff"])
            for k, x in report["windows"].items()
        ],
        "turns",
        sum(x["live_dir"] == x["model_dir"] for x in checks),
    )


if __name__ == "__main__":
    replay()
