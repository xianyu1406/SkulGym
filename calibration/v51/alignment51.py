"""Compare physical A/B identity, selected roles, and action/settlement timing separately."""

from collections import Counter
import csv, gzip
import numpy as np
import torch
from common51 import OLD, CFG, OUT, read, rows, write, csvout, csvread
from evaluation51 import starts, alternate_net
from batch5 import Engine, gather
from policy51 import decision, policies, alternate


def first_gap(frames, sim, fn):
    return next((k for k, (a, b) in enumerate(zip(frames, sim, strict=False)) if fn(a, b)), None)


def legacy(folder):
    old = csvread(OUT / "review/priority_pairs.csv")
    data = csvread(OLD / "results/final-differences.csv")
    by_id = {int(r["id"]): r for r in data}
    selected = [r for r in old if r["live_valid"] == "1" and r["sim_valid"] == "1"]
    results = {}
    expanded = []
    for metric in ("faster", "safety_first"):
        both = [r for r in selected if "tie" not in (r["live_" + metric], r["sim_" + metric])]
        results[metric] = dict(
            discriminated=len(both),
            agree=sum(t["live_" + metric] == t["sim_" + metric] for t in both),
        )
    results["rank_mismatch"] = sum(t["live_near_slot"] != t["sim_near_slot"] for t in selected)
    assert results["safety_first"] == dict(discriminated=23, agree=11)
    assert results["faster"] == dict(discriminated=23, agree=14)
    for r in selected:
        for b in ("near", "far"):
            t = by_id[int(r["live_" + b + "_id"])]
            expanded.append(t | dict(real=r["live_safety_first"], sim=r["sim_safety_first"]))
    csvout(folder / "legacy-first.csv", expanded)
    write(folder / "legacy-summary.json", results)
    src = read(OLD / "final/session.json")["trials"]
    sim = rows(OLD / "results/final-sim.jsonl.gz")
    recheck = []
    from signals import inference, CODES

    net = policies()
    for i in (32, 134, 83, 101):
        q = src[i]
        raw = rows(OLD / "final" / q["file"])
        k = (int(by_id[i]["first_cmd"]) - 1) // 4
        d = [x for x in raw if x["kind"] == "decision"][k]
        x = np.array(d["obs"], np.float32)
        y = np.array(sim[i]["decisions"][k]["obs"], np.float32)
        assert CODES[int(inference(net["low"], x).argmax())] == d["code"]
        for kind, cols in (
            ("facing", [16, 22, 28, 34]),
            ("wind", [11, 18, 19, 20, 21, 30, 31, 32, 33]),
        ):
            z = x.copy()
            z[cols] = y[cols]
            recheck.append(
                dict(
                    id=i,
                    case=q["name"],
                    command_tick=4 * k + 1,
                    group=kind,
                    live=d["code"],
                    sim=sim[i]["decisions"][k]["code"],
                    hybrid=CODES[int(inference(net["low"], z).argmax())],
                    live_dx=x[14] * 4,
                    sim_dx=y[14] * 4,
                    live_other_face=x[28],
                    sim_other_face=y[28],
                    live_other_phase=x[31],
                    sim_other_phase=y[31],
                )
            )
    csvout(folder / "legacy-sensitive.csv", recheck)
    print("legacy", results)


def paired_choice(folder, packages):
    data = []
    for stage, (trials, raw, sim) in packages.items():
        if stage != "live":
            continue
        for d, records in (("live", trials), ("sim", sim)):
            pool = [r for r in records if r["cohort"] == "blind"]
            ref = {(t["name"], t["rep"], t["policy"]): t for t in pool}
            for t in pool:
                if t["policy"] != "active":
                    continue
                a, b = [ref[t["name"], t["rep"], side] for side in ("near", "far")]

                def value(q):
                    s = q["summary"]
                    return (not s["kill"], s["loss"], s["frames"])

                win = (
                    "ineligible"
                    if a["summary"]["technical"] or b["summary"]["technical"]
                    else "near"
                    if value(a) < value(b)
                    else "far"
                    if value(b) < value(a)
                    else "tie"
                )
                data.append(
                    dict(
                        domain=d,
                        name=t["name"],
                        rep=t["rep"],
                        preference=win,
                        near_id=a["id"],
                        far_id=b["id"],
                        same_rank=a.get("near") == b.get("near"),
                        active_id=t["id"],
                        first_role="invalid"
                        if t["summary"]["technical"]
                        else "near"
                        if t["slot"] == t["near"]
                        else "far",
                        near_loss=a["summary"]["loss"],
                        far_loss=b["summary"]["loss"],
                        near_time=a["summary"]["frames"],
                        far_time=b["summary"]["frames"],
                    )
                )
    csvout(folder / "new-choices.csv", data)


def compare(folder, packages, device):
    gaps = []
    changes = []
    policy = policies()
    with gzip.open(folder / "frames.csv.gz", "wt", encoding="utf8", newline="") as f:
        log = csv.writer(f)
        log.writerow(
            "stage trial tick live_key sim_key live_slot sim_slot live_x closed_x fixed_x live_hp closed_hp fixed_hp hp_A hp_B fixed_A fixed_B live_loss closed_loss fixed_loss".split()
        )
        for stage, (trials, raw, sim) in packages.items():
            bank, order = starts(device, stage if stage != "live" else False)
            ids = [t["id"] for t in trials if raw[t["id"]].get("frames")]
            src = gather(bank, torch.tensor(ids, device=device))
            e = Engine(len(ids), device, repeat=1)
            e.load(src)
            size = max(len(raw[i]["frames"]) for i in ids)
            sequence = torch.tensor(
                [
                    [x["cmd"] for x in raw[i]["frames"]] + [0] * (size - len(raw[i]["frames"]))
                    for i in ids
                ],
                device=device,
            ).T
            # The same-input diagnostic replays the exact target order and keys. No injected positions.
            order = torch.tensor(
                [
                    [x["before"] for x in raw[i]["frames"]] + [0] * (size - len(raw[i]["frames"]))
                    for i in ids
                ],
                dtype=torch.int32,
                device=device,
            ).T
            logs = []
            for j, key in enumerate(sequence):
                if j % 4 == 0:
                    e.slots.copy_(order[j])
                logs.append(e.tick(key).clone())
            fixed = torch.cat(logs, 1).cpu().numpy()
            for i, y in zip(ids, fixed, strict=True):
                t = trials[i]
                r = raw[i]
                s = sim[i]
                common = dict(
                    stage=stage,
                    id=i,
                    name=t["name"],
                    rep=t["rep"],
                    arm=t.get("arm", t["policy"]),
                    cohort=t["cohort"],
                )
                a = [r["initial"], *r["frames"]]
                b = [s["initial"], *s["frames"]]
                key = first_gap(a, b, lambda m, n: m.get("cmd", 0) != n.get("cmd", 0))
                choice = next(
                    (
                        k * 4 + 1
                        for k, (m, n) in enumerate(
                            zip(r["decisions"], s["decisions"], strict=False)
                        )
                        if m["selected"] != n["selected"]
                    ),
                    None,
                )
                first = next(
                    (
                        k * 4 + 1
                        for k, (m, n) in enumerate(
                            zip(r["decisions"], s["decisions"], strict=False)
                        )
                        if m["active"] != n["active"]
                    ),
                    None,
                )
                limit = min(len(a) - 1, int(y[:, 0].sum()))
                dx = abs(np.array([u["x"] for u in a[1 : limit + 1]]) - y[:limit, 2] / 1000 + 5)
                idx = np.flatnonzero(dx > 0.005)
                gaps.append(
                    common
                    | dict(
                        live_near=t["near"],
                        sim_near=s["near"],
                        live_initial=t["slot"],
                        sim_initial=s["slot"],
                        same_slot=t["slot"] == s["slot"],
                        same_order=t["near"] == s["near"],
                        first_command=key,
                        first_selection=choice,
                        first_change=first,
                        first_motion=first_gap(a, b, lambda m, n: abs(m["x"] - n["x"]) > 0.005),
                        first_lock=first_gap(
                            a,
                            b,
                            lambda m, n: any(
                                v["dir"] != w["dir"]
                                for v, w in zip(m["actors"], n["actors"], strict=True)
                                if min(v["hp"], w["hp"]) > 0
                            ),
                        ),
                        first_wind=first_gap(
                            a,
                            b,
                            lambda m, n: any(
                                v["wind"] != w["wind"]
                                for v, w in zip(m["actors"], n["actors"], strict=True)
                            ),
                        ),
                        first_hp=first_gap(
                            a,
                            b,
                            lambda m, n: any(
                                v["hp"] != w["hp"]
                                for v, w in zip(m["actors"], n["actors"], strict=True)
                            ),
                        ),
                        live_loss=t["summary"]["loss"],
                        sim_loss=s["summary"]["loss"],
                        live_status=t["summary"]["status"],
                        sim_status=s["summary"]["status"],
                        fixed_n=limit,
                        fixed_first=int(idx[0] + 1) if idx.size else None,
                        mae=round(float(dx.mean()), 8) if limit else None,
                        fixed_loss=int(y[:limit, [19, 30]].sum()),
                        live_frames=len(a) - 1,
                        sim_frames=len(b) - 1,
                        live_first_hurt=next((k for k, x in enumerate(a) if k and x["loss"]), None),
                        sim_first_hurt=next((k for k, x in enumerate(b) if k and x["loss"]), None),
                    )
                )
                for k, m in enumerate(a[1:], 1):
                    v = b[k] if k < len(b) else {}
                    z = y[k - 1] if k <= limit else None
                    log.writerow(
                        [
                            stage,
                            i,
                            k,
                            m["cmd"],
                            v.get("cmd"),
                            m["before"],
                            v.get("before"),
                            m["x"],
                            v.get("x"),
                            z[2] / 1000 - 5 if z is not None else None,
                            m["hp"],
                            v.get("hp"),
                            z[4] if z is not None else None,
                            *[actor["hp"] for actor in m["actors"]],
                            z[12] if z is not None else None,
                            z[23] if z is not None else None,
                            m["loss"],
                            v.get("loss"),
                            z[19] + z[30] if z is not None else None,
                        ]
                    )
                if t["policy"] == "idle":
                    continue
                for trigger, tick in (("choice", choice), ("command", key)):
                    if tick is None:
                        continue
                    j = (tick - 1) // 4
                    left = r["decisions"][j]
                    right = s["decisions"][j]
                    x = np.array(left["obs"], np.float32)
                    u = np.array(right["obs"], np.float32)
                    if left["prior"] != right["prior"]:
                        u = alternate(u)
                    for label, cols in (
                        ("actor", [*range(11)]),
                        ("cd", [3, 72, 73, 74, 75]),
                        ("face_line", [16, 28, 22, 34]),
                        ("hp", [13, 25]),
                        ("distance", [14, 15, 26, 27, 23, 35]),
                        ("cues", [11, 18, 19, 20, 21, 30, 31, 32, 33]),
                        ("history", list(range(36, 72))),
                    ):
                        mix = x.copy()
                        mix[cols] = u[cols]
                        test = decision(
                            mix, t["policy"], alternate_net(policy, t), j == 0, left["age"]
                        )
                        changes.append(
                            common
                            | dict(
                                trigger=trigger,
                                tick=tick,
                                block=label,
                                live_key=left["code"],
                                sim_key=right["code"],
                                live_target=left["selected"],
                                sim_target=right["selected"],
                                hybrid_key=test["code"],
                                hybrid_target=left["prior"] ^ int(test["swap"]),
                                key_changed=test["code"] != left["code"],
                                choice_changed=test["swap"] != left["swap"],
                            )
                        )
    csvout(folder / "first-gap.csv", gaps)
    csvout(folder / "sensitivity.csv", changes)
    paired_choice(folder, packages)
    return gaps
