"""Open-loop comparison. The only alignment is subtracting each trace's first point."""

import argparse
import csv
import gzip
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
from controls import COMMON, shared_real, shared_sim
from fit import CONFIG, describe, repeatability
from records import DATA, ROOT, dash_starts, load, step_keys, write

import skulgym
from skulgym import Rules, SkulGym
from skulgym import layout as L
from skulgym.replay import Recorder

COLS = [L.X, L.Y, L.FACE, L.GROUND, L.JUMPS, L.DASH, L.DCD, L.T]


def legacy(keys):
    with tempfile.TemporaryDirectory(prefix="sg-compare-") as temp:
        x = Path(temp) / "inputs.npy"
        y = Path(temp) / "old.npy"
        np.save(x, keys)
        subprocess.run(
            [sys.executable, str(ROOT / "tools/legacy.py"), "--batch", str(x), "--output", str(y)],
            cwd=ROOT,
            check=True,
        )
        return np.load(y, allow_pickle=False)


def simulate(keys, c, device, backend="warp", tape=None):
    e = SkulGym(keys.shape[1], device=device, backend=backend, config=c, reuse_buffers=True)
    record = Recorder(e) if tape else None
    origin = e.state.clone()
    buf = [origin]
    common = []
    for a in torch.as_tensor(keys, device=e.device).unbind():
        out = e.step(a) if record is None else record.step(a)
        common.append(shared_sim(e.state, origin, buf[-1], c.hz)[0])
        buf.append(e.state.clone())
        if out[2].device.type == "cpu" and (out[2].any() or out[3].any()):
            raise ValueError("unplanned episode boundary")
    if record is not None:
        record.tape().save(tape)
    buf = torch.stack(buf).cpu()
    assert torch.equal(buf[:, 0, L.T], torch.arange(len(buf)) * c.repeat)
    return buf.numpy()[:, :, COLS], torch.stack(common).cpu().numpy(), buf


def ranges(s, ticks=24):
    # Starts and exclusive ends. A new dash truncates its predecessor.
    starts = np.flatnonzero(s[:, 5] == ticks - 1).tolist()
    ends = {}
    for i, v in enumerate(starts):
        limit = min(v + ticks, starts[i + 1] if i + 1 < len(starts) else len(s))
        ends[v] = next((j for j in range(v + 1, limit) if s[j, 5] == 0 and s[j - 1, 5] > 1), limit)
    return ends


def real_ranges(rows):
    starts = dash_starts(rows)
    return {
        i: next(
            (k for k in range(i + 1, len(rows)) if rows[k]["actionType"] != "Dash" or k in starts),
            len(rows),
        )
        for i in starts
    }


def pair_attempts(attempts, actual, simulated):
    # Report nonresponse separately from timing error. No series is re-aligned.
    for j, i in enumerate(attempts):
        stop = min(i + 4, attempts[j + 1] if j + 1 < len(attempts) else i + 4)

        def first(events, lo=i, hi=stop):
            return next((v for v in events if lo <= v < hi), None)

        yield i, first(actual), first(simulated)


def measure(t, sim, ticks):
    n = len(t.states)
    st = sim[:n]
    real, valid = shared_real(t.states)
    assert valid[:, [0, 1, 4, 5]].all()
    rx, ry = real[:, 0], real[:, 1]
    sx, sy = ((st[:, a] - st[0, a]) / 1000 for a in (0, 1))
    actual_dash = real_ranges(t.states)
    computed_dash = ranges(st, ticks)
    actual_jump = [j for j, s in enumerate(t.states) if s["actionType"] == "Jump"]
    sim_jump = (1 + np.flatnonzero(np.diff(st[:, 4]) < 0)).tolist()
    g = real[:, 5].astype(bool)
    sg = st[:, 3].astype(bool)

    def flat_end(ground):
        return (1 + np.flatnonzero(~ground[:-1] & ground[1:])).tolist()

    land, sim_land = flat_end(g), flat_end(sg)
    events = []
    metrics = defaultdict(list)
    metrics["x"] = np.abs(sx[1:] - rx[1:]).tolist()
    metrics["y"] = np.abs(sy[1:] - ry[1:]).tolist()
    counts = Counter()

    def event(kind, press, a, b):
        counts[kind + "_attempts"] += 1
        counts[kind + "_live"] += int(a is not None)
        counts[kind + "_sim"] += int(b is not None)
        counts[kind + "_miss"] += int(a is not None and b is None)
        counts[kind + "_spurious"] += int(a is None and b is not None)
        events.append(dict(event=kind, request=press, live=a, sim=b))

    for kind, bit, live, model in (
        ("jump", 16, actual_jump, sim_jump),
        ("dash", 32, actual_dash, computed_dash),
    ):
        presses = [i for i, r in enumerate(t.states) if i and r["pressed"] & bit]
        for q, (press, a, b) in enumerate(pair_attempts(presses, live, model)):
            event(kind, press, a, b)
            if kind == "dash" and q > 0:
                event("recast", press, a, b)
            if a is None or b is None:
                continue
            metrics[kind + "_start"].append(abs(a - b))
            if kind == "dash":
                ea, eb = actual_dash[a], computed_dash[b]
                metrics["dash_end"].append(abs(ea - eb))
                metrics["dash_distance"].append(
                    abs(abs(rx[ea - 1] - rx[a - 1]) - abs(sx[eb - 1] - sx[b - 1]))
                )
                metrics["dash_signed"].append(
                    abs((rx[ea - 1] - rx[a - 1]) - (sx[eb - 1] - sx[b - 1]))
                )
                events.append(dict(event="dash_end", request=press, live=ea, sim=eb))
    if actual_jump and sim_jump:
        metrics["jump_height"].append(abs(max(ry) - max(sy)))
    counts["land_miss"] = max(0, len(land) - len(sim_land))
    counts["land_spurious"] = max(0, len(sim_land) - len(land))
    for a, b in zip(land, sim_land, strict=False):
        metrics["landing_time"].append(abs(a - b))
        metrics["landing_x"].append(abs(rx[a] - sx[b]))
        events.append(dict(event="land", request=None, live=a, sim=b))
    if t.name in ("dash_resume", "dash_resume_back", "dash_then_run", "dash_then_reverse"):
        # Use the first stride in the commanded direction after the action ends.
        # No requirement that V1 already have the correct running speed.
        def resume(x, starts):
            if not starts:
                return None
            j = min(starts)
            return next(
                (
                    i
                    for i in range(starts[j], n)
                    if (x[i] - x[i - 1]) * ({1: -1, 2: 1}.get(t.states[i]["held"] & 3, 0)) > 1e-4
                ),
                None,
            )

        ra, rb = resume(rx, actual_dash), resume(sx, computed_dash)
        event("resume", None, ra, rb)
        if ra is not None and rb is not None:
            metrics["resume_time"].append(abs(ra - rb))
    first = None
    ever = []
    for i in range(1, n):
        issues = []
        if abs(sx[i] - rx[i]) > 0.002:
            issues.append("x")
        if abs(sy[i] - ry[i]) > 0.002:
            issues.append("y")
        if g[i] != sg[i]:
            issues.append("ground")
        if real[i, 4] != st[i, 2]:
            issues.append("facing")
        if (i in actual_dash) != (i in computed_dash):
            issues.append("dash")
        if (i in actual_jump) != (i in sim_jump):
            issues.append("jump")
        if issues and first is None:
            first = {
                "frame": i,
                "fields": issues,
                "dx": float(sx[i] - rx[i]),
                "dy": float(sy[i] - ry[i]),
            }
        ever.extend(issues)
    return {
        "samples": dict(metrics),
        "counts": dict(counts),
        "events": events,
        "first": first,
        "mismatch_frames": dict(Counter(ever)),
    }, np.column_stack((sx, sy, sg, st[:, 2]))


def summary(rows):
    counters = Counter()
    values = defaultdict(list)
    for name, r in rows:
        counters.update(r["counts"])
        for metric, vs in r["samples"].items():
            values[metric].extend((float(v), name, i) for i, v in enumerate(vs, 1))
    totals = {}
    for key, vs in values.items():
        v, name, at = max(vs)
        totals[key] = describe([x[0] for x in vs]) | {
            "worst": name,
            "sample_index": at,
            "worst_value": v,
        }
    return {
        "errors": totals,
        "events": dict(counters),
        "divergent_trials": sum(r["first"] is not None for _, r in rows),
        "n": len(rows),
    }


def run(folder, frozen, report, device):
    if (
        Path.cwd().resolve() != ROOT
        or Path(skulgym.__file__).resolve().parent != ROOT / "src/skulgym"
    ):
        raise RuntimeError("Start in main project with its own interpreter")
    report.mkdir(exist_ok=True, parents=True)
    fit = json.loads((report / "fit.json").read_text())
    assert hashlib.sha256(frozen.read_bytes()).hexdigest() == fit["frozen_sha256"]
    c = Rules.load(frozen)
    cases = list(load(folder)) + list(load(folder.parent / "blind", blind=True))
    by_keys = {}
    for t in cases:
        key = tuple(t.case["keys"] + [0] * (128 - len(t.case["keys"])))
        assert by_keys.setdefault(key, t.case["split"]) == t.case["split"]
    clean = [t for t in cases if t.valid]
    n = max(len(t.case["keys"]) for t in clean)
    lengths = [len(t.case["keys"]) for t in clean]
    keys = np.array(
        [step_keys(t.case["keys"]) + [0] * (n - m) for t, m in zip(clean, lengths, strict=True)],
        dtype=np.int64,
    ).T.copy()
    old = legacy(keys)
    current, common, full = simulate(keys, c, device, tape=report / "movement.npz")
    rust_ok = None
    if device == "cuda":
        _, _, ref = simulate(keys, c, "cpu", "rust")
        rust_ok = torch.equal(ref, full)
        assert rust_ok
    ids = [i for i, t in enumerate(clean) if t.case["repeat4"]]
    # Keep row indices fixed. Each carries a distinct initial PRNG key.
    coarse, _, coarse_full = simulate(keys[::4].copy(), replace(c, repeat=4), device)
    coarse = coarse[:, ids]
    coarse_full = coarse_full[:, ids]
    same = torch.equal(coarse_full, full[::4, ids])
    results = {}
    output = []
    index = []
    counts = Counter()
    valid_frames = 0
    for i, t in enumerate(clean):
        real, valid = shared_real(t.states)
        steps = len(real)
        counts.update(t.missing)
        valid_frames += steps
        a, base = measure(t, old[:, i], 9)
        b, sim = measure(t, current[:, i], c.dash_ticks)
        case = {
            "file": t.file,
            "name": t.name,
            "rep": t.case["rep"],
            "split": t.case["split"],
            "v1": a,
            "v2": b,
            "repeat4": t.case["repeat4"],
        }
        output.append(case)
        for tag in ("v1", "v2"):
            metrics = case[tag]["samples"]
            case[tag]["peak_x"] = max(metrics["x"])
            case[tag]["peak_y"] = max(metrics["y"])
        for j, s in enumerate(t.states):
            v = common[j - 1, i] if j else np.zeros(6)
            index.append(
                [
                    t.file,
                    t.case["split"],
                    j,
                    s["frame"],
                    s["unityFrame"],
                    s["dt"],
                    t.case["keys"][j - 1] if j else 0,
                    s["held"],
                    s["pressed"],
                    s["released"],
                    s["actionType"],
                    s["motionTime"],
                    s["dashReady"],
                    s["dashCd"],
                    s["taken"],
                    *real[j],
                    *valid[j].astype(int),
                    *base[j],
                    *sim[j],
                    float(sim[j, 0] - real[j, 0]),
                    float(sim[j, 1] - real[j, 1]),
                    *v[2:4],
                ]
            )
    for group in ("fit", "holdout", "blind"):
        subset = [x for x in output if x["split"] == group]
        results[group] = {
            tag: summary([(r["file"], r[tag]) for r in subset]) for tag in ("v1", "v2")
        }
    coarse_errors = [[], []]
    for rank, idx in enumerate(ids):
        t = clean[idx]
        if t.case["split"] != "holdout":
            continue
        real, _ = shared_real(t.states)
        for k in (0, 1):
            x = coarse[: len(real[::4]), rank, k]
            coarse_errors[k].extend(abs((x[1:] - x[0]) / 1000 - real[4::4, k]))
    results["repeat4"] = {
        "n": len(ids),
        "holdout": sum(clean[i].case["split"] == "holdout" for i in ids),
        "blind": sum(clean[i].case["split"] == "blind" for i in ids),
        "states_equal_to_repeat1": same,
        "max_abs_int": int((coarse_full - full[::4, ids]).abs().max()),
        "x": describe(coarse_errors[0]),
        "y": describe(coarse_errors[1]),
    }
    results["meta"] = {
        "device": device,
        "package": skulgym.__file__,
        "python": sys.executable,
        "cuda_rust_equal": rust_ok,
        "clean": len(clean),
        "samples_including_starts": valid_frames,
        "missing": dict(counts),
        "issues": {t.file: t.issues for t in cases if not t.valid},
        "natural": repeatability(clean),
        "rule_hash": skulgym.env.fingerprint(c),
    }
    write(report / "summary.json", results)
    write(
        report / "events.json",
        [
            {
                k: r[k]
                if k not in ("v1", "v2")
                else {u: v for u, v in r[k].items() if u != "samples"}
                for k in r
            }
            for r in output
        ],
    )
    cols = [
        "file",
        "split",
        "tick",
        "frame",
        "unityFrame",
        "dt",
        "action",
        "held",
        "pressed",
        "released",
        "actionType",
        "motionTime",
        "dashReady",
        "dashCd",
        "taken",
        *COMMON,
        *["valid_" + k for k in COMMON],
        "v1_x",
        "v1_y",
        "v1_ground",
        "v1_facing",
        "v2_x",
        "v2_y",
        "v2_ground",
        "v2_facing",
        "error_x",
        "error_y",
        "v2_vx",
        "v2_vy",
    ]
    with gzip.open(report / "frames.csv.gz", "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(index)
    with (report / "air_chain.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        name = next(t.file for t in clean if t.name == "air_chain")
        w.writerows(r for r in index if r[0] == name)
    print("validated", len(clean), "of", len(cases), "repeat4", results["repeat4"])
    for tag in ("v1", "v2"):
        d = results["holdout"][tag]
        print(
            tag,
            "events",
            d["events"],
            "errors",
            {k: round(v["max"], 6) for k, v in d["errors"].items()},
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, default=DATA / "raw")
    p.add_argument("--config", type=Path, default=CONFIG / "flat.json")
    p.add_argument("--out", type=Path, default=DATA)
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    a = p.parse_args()
    run(a.data, a.config, a.out, a.device)
