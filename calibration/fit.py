"""Infer kinematics only from trajectories pre-labelled fit. No holdout access."""

import argparse
import hashlib
import json
from collections import defaultdict
from statistics import median

import numpy as np
from records import DATA, PLAN_SHA, ROOT, dash_starts, load, write

CONFIG = ROOT / "configs/v2"


def describe(values):
    a = np.asarray(values, dtype=float)
    if not len(a):
        return {"n": 0, "median": None, "p95": None, "max": None}
    return dict(
        n=len(a), median=float(np.median(a)), p95=float(np.percentile(a, 95)), max=float(np.max(a))
    )


def repeatability(traces):
    groups = defaultdict(list)
    for t in traces:
        if t.valid:
            groups[t.name].append(t)
    rows = {}
    for key, ts in groups.items():
        if len(ts) < 2:
            continue
        x, y = (np.ptp([t.coord(axis) for t in ts], axis=0) for axis in "XY")
        rows[key] = {
            "n": len(ts),
            "x_range": float(x.max()),
            "y_range": float(y.max()),
            "same_events": len(
                {tuple((s["actionType"], s["grounded"], s["facing"]) for s in t.states) for t in ts}
            )
            == 1,
        }
    return rows


def estimate(traces):
    if any(t.case["split"] != "fit" for t in traces):
        raise ValueError("Holdout must never enter fit")
    clean = [t for t in traces if t.valid]
    runs = repeatability(clean)
    if len(runs) < 40 or min(v["n"] for v in runs.values()) < 3:
        raise ValueError("insufficient clean replicates")

    def where(*names):
        return [t for t in clean if t.name in names]

    dt = median(s["dt"] for t in clean for s in t.states)
    hz = round(1 / dt)
    vx = [
        abs(s["vx"])
        for t in where("right_stop", "reverse", "left_stop")
        for s in t.states
        if s["held"] & 3
    ]
    speed = median(vx)
    # Unity reports vertical velocity after integration. Exclude ground clipping.
    falls = []
    starts = [[], []]
    lower = []
    for t in clean:
        if dash_starts(t.states):
            continue
        for j, b in enumerate(t.states[1:], 1):
            a = t.states[j - 1]
            if b["grounded"]:
                continue
            lower.append(-b["vy"])
            if b["actionType"] == "Jump":
                starts[int(not a["grounded"])].append(b["vy"])
            elif not a["grounded"]:
                falls.append((a["vy"] - b["vy"]) * hz)
    g = median(falls)
    jump, air = [median(group) + g / hz for group in starts]
    curves = []
    durations = []
    for t in where(
        "dash_neutral", "dash_right", "dash_faced_left", "dash_left", "air_8", "air_20", "air_32"
    ):
        (i,) = dash_starts(t.states)
        end = next(j for j in range(i, len(t.states)) if t.states[j]["actionType"] != "Dash")
        durations.append(end - i)
        curves.append(np.abs(np.diff(t.coord("X")[i - 1 : end])))
    duration = int(median(durations))
    assert min(durations) == max(durations)
    curve = np.median(curves, axis=0)
    keys = {}
    for t in clean:
        if t.name.startswith("dash_pair_"):
            gap = int(t.name.split("_")[-1])
            keys.setdefault(gap, []).append(len(dash_starts(t.states)) == 2)
    rejected = sorted(k for k, vals in keys.items() if not any(vals))
    window = max(k for k, vals in keys.items() if k < min(rejected) and all(vals))
    resume = min(k for k, vals in keys.items() if k > max(rejected) and all(vals))
    assert window + 1 == min(rejected) and max(rejected) + 1 == resume
    params = {
        "motion_v2": 1,
        "dash_ticks": duration,
        "dash_window": window,
        "dash_cd": resume - window,
        "dash_curve": np.rint(curve * 1e6).astype(int).tolist(),
    }
    for name, u in {
        "speed": speed / hz,
        "gravity": g / hz**2,
        "jump": jump / hz,
        "air_jump": air / hz,
    }.items():
        base = round(u * 1000)
        params[name] = base
        params[name + "_sub"] = round(u * 1e6) - base * 1000
    baseline = where("jump_tap")[0].coord("Y")
    phase = np.arange(1, duration + 1)
    path = np.cumsum(curve)
    constant = np.dot(phase, path) / np.dot(phase, phase)
    offsets = np.array(
        [[s["footX"] - s["x"], s["footY"] - s["y"]] for t in clean for s in t.states]
    )
    origins = [s["footY"] for t in clean for s in t.states if s["grounded"]]
    stats = dict(
        schema=2,
        precommit=PLAN_SHA,
        fit_trials=len(clean),
        fit_groups=len(runs),
        natural_first=runs,
        hz=hz,
        dt=dt,
        speed=speed,
        gravity=g,
        jump=jump,
        air_jump=air,
        speed_samples=len(vx),
        gravity_samples=len(falls),
        jump_samples=list(map(len, starts)),
        release_to_stop_frames=median(
            next(
                i
                for i in range(1, len(t.states))
                if t.states[i]["released"] & 3 and abs(t.states[i]["vx"]) < 1e-5
            )
            - next(i for i in range(1, len(t.states)) if t.states[i]["released"] & 3)
            + 1
            for t in where("right_stop", "left_stop")
        ),
        observed_fall_lower_bound=max(lower),
        ground_y_range=[min(origins), max(origins)],
        transform_to_foot_median=np.median(offsets, axis=0).tolist(),
        transform_to_foot_range=np.ptp(offsets, axis=0).tolist(),
        dash_distance=float(sum(curve)),
        dash_samples=len(curves),
        dash_duration=duration,
        recast={k: sum(v) for k, v in sorted(keys.items())},
        resume=resume,
        horizontal_constant_lsq_error=describe(abs(phase * constant - path)),
        matched_endpoint_constant_error=describe(abs(phase * path[-1] / duration - path)),
        jump41_mm_only_error=abs(
            41 * params["jump"] / 1000
            - 41 * 42 * params["gravity"] / 2000
            - float(baseline[4 + 41])
        ),
        curve_rounding_max=float(np.max(np.abs(np.array(params["dash_curve"]) / 1e6 - curve))),
        provenance={
            "speed": "measured vx and displacement",
            "gravity": "fit first differences of free-air vy",
            "jump": "fit grounded impulse before gravity",
            "air_jump": "fit airborne impulse before gravity",
            "accel_drag": "instant at 60 Hz resolution, sub-frame acceleration not identifiable",
            "fall_limit": "unidentified, inherited 380 mm/tick; no plateau",
            "dash_curve": "fitted median signed-distance magnitude per tick, micro-units",
            "dash_ticks": "observed running action window",
            "dash_window": "observed second-press boundary",
            "dash_cd": "derived from independent recast probes, verified against third_ready",
            "dash_safe": "inherited 7 for combat only, UNVERIFIED; flat mode has no damage",
            "arena": "all unlisted values inherited, no combat calibration",
        },
    )
    return params, stats


def contact(folder):
    results = {}
    for mode in ("contact", "contact-air"):
        obj = json.loads((folder / mode / "contact.json").read_text())
        assert all(
            obj[k]
            for k in ("isolated", "matched", "game_exited", "save_unchanged", "bridge_removed")
        )
        rows = obj["trials"]
        data = {}
        for i in sorted({v["offset"] for v in rows}):
            group = [r for r in rows if r["offset"] == i]
            assert len(group) == 6 and all(
                r["status"] == "ok" and r["contactSource"] == "Ent" for r in group
            )
            by_mode = {
                dash: [r["damage"] for r in group if r["dash"] == dash] for dash in (False, True)
            }
            assert (
                by_mode[False] == [5.0] * 3
                and len(by_mode[True]) == 3
                and len(set(by_mode[True])) == 1
            )
            data[i] = by_mode[True][0]
        results[mode] = data
    ground = results["contact"]
    assert list(ground) == list(range(1, 26))
    boundary = max(i for i, d in ground.items() if d == 0)
    assert all((d == 0) == (i <= boundary) for p in results.values() for i, d in p.items())
    return boundary, results


def run(folder=DATA / "raw", output=CONFIG, report=DATA):
    params, stats = estimate(list(load(folder, "fit")))
    output.mkdir(exist_ok=True, parents=True)
    report.mkdir(exist_ok=True, parents=True)
    if (folder.parent / "contact-air/contact.json").exists():
        boundary, stats["melee_response"] = contact(folder.parent)
        stats["provenance"]["dash_safe"] = (
            "measured by paired default-priority Ent melee. Disabled in flat mode."
        )
        write(output / "motion.json", params | {"dash_safe": boundary})
    else:
        write(output / "motion.json", params)
    flat = params | dict(
        flat=1,
        width=30000,
        spawn_x=12000,
        boss_spawn_x=24000,
        spawn_jitter=0,
        repeat=1,
        ledge1_y=0,
        ledge2_y=0,
        boss_speed=0,
        dash_safe=0,
    )
    write(output / "flat.json", flat)
    stats["frozen_sha256"] = hashlib.sha256((output / "flat.json").read_bytes()).hexdigest()
    write(report / "fit.json", stats)
    print("Frozen from fit only", stats["frozen_sha256"], params)


if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=DATA / "raw")
    parser.add_argument("--out", type=Path, default=CONFIG)
    parser.add_argument("--report", type=Path, default=DATA)
    args = parser.parse_args()
    run(args.data, args.out, args.report)
