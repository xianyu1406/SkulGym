"""Separate open-loop movement discrepancies from the first difference in target or action."""

import json, gzip, csv
import numpy as np
import torch
from common511 import OUT, V51, CFG, ROOT, read, rows, csvout, write, csvread
from sim511 import banks
from batch5 import Engine, gather
from evaluation51 import starts as legacy_bank


def first(a, b, fn):
    return next((j for j, (u, v) in enumerate(zip(a, b, strict=False)) if fn(u, v)), None)


def drift(folder, phase, records, raw, simulation, device, legacy=False):
    if legacy:
        bank, order = legacy_bank(device, phase == "pressure")
    else:
        bank, order = banks(phase, device)
    ids = [t["id"] for t in records if raw.get(t["id"], {}).get("frames")]
    selected = [next(t for t in records if t["id"] == i) for i in ids]
    # Same exact sample row and initial RNG as the equivalent independent simulation.
    ix = torch.tensor(ids, device=device)
    n = len(ids)
    e = Engine(n, device, repeat=1)
    e.load(gather(bank, ix))
    horizon = max(len(raw[i]["frames"]) for i in ids)
    cmds = torch.tensor(
        [
            [q["cmd"] for q in raw[i]["frames"]] + [0] * (horizon - len(raw[i]["frames"]))
            for i in ids
        ],
        device=device,
    ).T
    slots = torch.tensor(
        [
            [q["before"] for q in raw[i]["frames"]] + [0] * (horizon - len(raw[i]["frames"]))
            for i in ids
        ],
        device=device,
        dtype=torch.int32,
    ).T
    trace = []
    for j, code in enumerate(cmds):
        if j % 4 == 0:
            e.slots.copy_(slots[j])
        trace.append(e.tick(code).clone())
    log = torch.cat(trace, 1).cpu().numpy()
    differences = []
    stage = ("old-" if legacy else "") + phase
    with gzip.open(folder / (stage + "-frames.csv.gz"), "wt", encoding="utf8", newline="") as f:
        out = csv.writer(f)
        heading = "id tick aligned live_cmd sim_cmd live_slot sim_slot x_live x_fixed x_closed hp_live hp_fixed hp_closed cd_live cd_fixed cd_closed loss_live loss_fixed loss_closed".split()
        for slot in ("A", "B"):
            for k in ("x", "hp", "age", "face", "damage"):
                heading.extend(
                    [slot + "_" + k + "_" + mode for mode in ("live", "fixed", "closed")]
                )
        out.writerow(heading)
        for i, t, y in zip(ids, selected, log, strict=True):
            x = raw[i]
            z = simulation[i]
            assert z["id"] == i
            a = [x["initial"], *x["frames"]]
            b = [z["initial"], *z["frames"]]
            lim = min(len(a) - 1, int(y[:, 0].sum()))
            dx = abs(np.array([r["x"] for r in a[1 : lim + 1]]) - y[:lim, 2] / 1000 + 5)
            shift = np.flatnonzero(dx > 0.005)
            cmd_gap = first(a, b, lambda p, q: p.get("cmd", 0) != q.get("cmd", 0))
            gap = first(a, b, lambda p, q: abs(p["x"] - q["x"]) > 0.005)
            fixed_hurt = next((k + 1 for k, r in enumerate(y[:lim]) if r[19] + r[30]), None)
            live_hurt = next((k + 1 for k, r in enumerate(a[1:]) if r["loss"]), None)
            sim_hurt = next((k + 1 for k, r in enumerate(b[1:]) if r["loss"]), None)
            result = dict(
                stage=stage,
                id=i,
                name=t["name"],
                rep=t["rep"],
                lead=t.get("lead", 0),
                arm=t.get("arm", t["policy"]),
                live_order=t["near"],
                sim_order=z["near"],
                live_target=t["slot"],
                sim_target=z["slot"],
                live_cd=round(a[0]["cd"] * 42),
                sim_cd=round(b[0]["cd"] * 42),
                shared_fixed=lim,
                mae=round(float(dx.mean()), 8) if lim else None,
                fixed_first_x=int(shift[0]) + 1 if len(shift) else None,
                fixed_first_hurt=fixed_hurt,
                fixed_loss=int(y[:lim, [19, 30]].sum()),
                live_first_hurt=live_hurt,
                sim_first_hurt=sim_hurt,
                live_loss=t["summary"]["loss"],
                sim_loss=z["summary"]["loss"],
                first_cmd=cmd_gap,
                first_slot=first(a, b, lambda u, v: u.get("before") != v.get("before")),
                first_closed_x=gap,
                first_wind=first(
                    a,
                    b,
                    lambda u, v: any(
                        l["wind"] != r["wind"]
                        for l, r in zip(u["actors"], v["actors"], strict=True)
                    ),
                ),
                first_face=first(
                    a,
                    b,
                    lambda u, v: any(
                        l["dir"] != r["dir"]
                        for l, r in zip(u["actors"], v["actors"], strict=True)
                        if min(l["hp"], r["hp"]) > 0
                    ),
                ),
                pre_action_x=bool(gap != None and (cmd_gap == None or gap < cmd_gap)),
                live_first_kill=t["summary"]["first"],
                sim_first_kill=z["summary"]["first"],
                live_end=len(a) - 1,
                sim_end=len(b) - 1,
                live_post=t["summary"]["post_loss"],
                sim_post=z["summary"]["post_loss"],
            )
            for k in range(2):
                actor = a[0]["actors"][k]
                enemy = b[0]["actors"][k]
                slot = "AB"[k]
                result.update(
                    {
                        slot + "_live_dx": actor["x"] - a[0]["x"],
                        slot + "_sim_dx": enemy["x"] - b[0]["x"],
                        slot + "_live_dir": actor["dir"],
                        slot + "_sim_dir": enemy["dir"],
                        slot + "_live_phase": actor["phase"],
                        slot + "_sim_phase": enemy["phase"],
                        slot + "_live_wind": actor["wind"],
                        slot + "_sim_wind": enemy["wind"],
                    }
                )
            differences.append(result)
            for j, f0 in enumerate(a[1:], 1):
                v = b[j] if j < len(b) else {}
                r = y[j - 1] if j <= lim else None
                at = [
                    i,
                    j,
                    j - t.get("lead", 0),
                    f0["cmd"],
                    v.get("cmd"),
                    f0["before"],
                    v.get("before"),
                    f0["x"],
                    r[2] / 1000 - 5 if r is not None else None,
                    v.get("x"),
                    f0["hp"],
                    r[4] if r is not None else None,
                    v.get("hp"),
                    round(f0["cd"] * 42),
                    r[36] if r is not None else None,
                    round(v.get("cd", 0) * 42) if v else None,
                    f0["loss"],
                    r[19] + r[30] if r is not None else None,
                    v.get("loss"),
                ]
                for k in range(2):
                    for j0, name in enumerate(("x", "hp", "phase", "dir", "hit")):
                        m = r[11 + 11 * k + j0] if r is not None else None
                        at.extend(
                            [
                                f0["actors"][k][name],
                                m / 1000 - 5 if m != None and name == "x" else m,
                                v["actors"][k][name] if v else None,
                            ]
                        )
                out.writerow(at)
    return differences


def old_checks(folder, device):
    results = []
    states = []
    decisions = []
    comparisons = []
    for label, ids in (("pressure", [27, 53, 96, 159, 173, 202, 221, 250]), ("live", [12, 172])):
        m = read(V51 / label / "session.json")
        records = [m["trials"][i] for i in ids]
        sim = rows(
            V51 / "results" / ("sim.jsonl.gz" if label == "live" else "pressure-sim.jsonl.gz")
        )
        raw = {}
        for t in records:
            d = rows(V51 / label / t["file"])
            initial = next(q for q in d if q["kind"] == "initial")
            prep = [q for q in d if q["kind"] == "prep"][-32:]
            series = [q for q in d if q["kind"] == "frame"]
            calls = [q for q in d if q["kind"] == "decision"]
            for j, f in enumerate([*prep, *series[:32]], 1 - len(prep)):
                row = dict(
                    stage=label,
                    id=t["id"],
                    name=t["name"],
                    tick=j,
                    cmd=f["cmd"],
                    hp=f["hp"],
                    x=f["x"],
                    mode=f["mode"],
                    face=f["face"],
                    cd=round(42 * f["cd"]),
                    held=f["held"],
                    pressed=f["pressed"],
                    released=f["released"],
                    dash=f["dash"],
                    onset=f["began"],
                    loss=f["loss"],
                    source=[q[0] for q in f["contacts"] if q[2] > 0],
                )
                for n, actor in enumerate(f["actors"]):
                    row.update(
                        {
                            "AB"[n] + "_" + k: actor[k]
                            for k in ("id", "hp", "x", "dir", "phase", "wind", "seq")
                        }
                    )
                states.append(row)
            record = dict(initial=initial, frames=series, decisions=calls)
            raw[t["id"]] = record
            first_hurt = next((j for j, q in enumerate(series, 1) if q["loss"]), None)
            for c in calls[:4]:
                j = c["t"]
                span = series[j : j + 4]
                decisions.append(
                    dict(
                        stage=label,
                        id=t["id"],
                        time=j,
                        case=t["name"],
                        choices=c["choices"],
                        submitted=c["code"],
                        expanded=[x["cmd"] for x in span],
                        dash=any(x["dash"] for x in span),
                        pre_contact=first_hurt != None and j < first_hurt,
                        cd=round((initial if j == 0 else series[j - 1])["cd"] * 42),
                        loss=sum(q["loss"] for q in span),
                    )
                )
        results.extend(drift(folder, label, records, raw, sim, device, True))
        for first, second in ((96, 173),) if label == "pressure" else ((12, 172),):
            a = raw[first]
            b = raw[second]
            x = a["initial"]
            y = b["initial"]
            u = dict(
                stage=label,
                a=first,
                b=second,
                cd_a=round(x["cd"] * 42),
                cd_b=round(y["cd"] * 42),
                first_cmd=first_gap_frames(a, b),
                first_a=a["decisions"][0]["code"],
                first_b=b["decisions"][0]["code"],
            )
            for k in range(2):
                for header, r in (("a", x), ("b", y)):
                    e = r["actors"][k]
                    for col in ("dir", "phase", "wind", "hp"):
                        u[f"{header}_{k}_" + col] = e[col]
                    u[f"{header}_{k}_dx"] = e["x"] - r["x"]
            comparisons.append(u)
    csvout(folder / "legacy-starts.csv", comparisons)
    csvout(folder / "legacy-commands.csv", decisions)
    csvout(folder / "legacy-32.csv", states)
    csvout(folder / "legacy-differences.csv", results)


def first_gap_frames(a, b):
    gap = first(a["frames"], b["frames"], lambda u, v: u["cmd"] != v["cmd"])
    return gap + 1 if gap != None else None
