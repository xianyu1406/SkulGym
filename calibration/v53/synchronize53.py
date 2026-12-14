"""Bounded replay over entire trials. Share a physical bank across the tested controllers."""

from common53 import *
from match53 import *
from itertools import islice
import time, ast, gc


def passive():
    plan = []
    tapes = []
    for t in read(OUT / "screen/session.json")["trials"]:
        if t["status"] != "passive":
            continue
        data = list(stream(OUT / "screen" / t["file"]))
        ids = t["ids"]
        s = data[0]["state"]
        origin = s["x"]
        r = dict(
            id=t["id"],
            seed=t["seed"],
            arm="idle",
            rep=1,
            name=t["name"],
            ids=ids,
            start=body(s, ids, origin),
            frames=[],
            spawn=[round(loc(s, u)[0] - origin, 5) for u in ids],
            triggers=[],
        )
        owners = keepers(s)
        for j, q in enumerate(data[1:], 1):
            old = s
            s = q["state"]
            b = body(s, ids, origin)
            d = damage(s, ids, old)
            r["frames"].append(
                b
                | dict(
                    code=q["key"],
                    casts=[
                        ids.index(e["src"])
                        for e in s["events"]
                        if e["kind"] == "cast" and e["src"] in ids
                    ],
                    killed=d["killed"],
                    dealt=d["dealt"],
                    contacts=[
                        (ids.index(e[0]) if e[0] in ids else -1, *e[1:]) for e in d["contacts"]
                    ],
                )
            )
            for e in s["events"]:
                if e["kind"] == "fire" and e["src"] in owners:
                    r["triggers"].append(dict(tick=j, kind="fire", x=e["x"] - origin))
        tapes.append(r)
        plan.append(stream_plan(r, t | dict(keys=[])))
    return plan, tapes


def common_data(real, src, domain):
    return dict(
        phase=real["phase"],
        id=real["id"],
        seed=real["seed"],
        arm=real["arm"],
        name=real["name"],
        rep=real["rep"],
        mode=domain,
        eligible=int(real["valid"] == "1" and src["valid"]),
        real_coverage=int(real.get("three_cover") or 0),
        sim_coverage=src["three_cover"],
        live_clean=real["clean"],
        sim_clean=src["clean"],
        real_loss=real["loss"],
        sim_loss=src["loss"],
    )


def run_group(plan, data, records, models, device, store, phase, sim_writer=None, difference=None):
    initial = {label: start(plan, label, device) for label in ("old", "calibrated", "spawn")}
    open_banks = dict(
        old=initial["old"], spawn=initial["spawn"], aligned=to_bank(data, initial["spawn"], device)
    )
    combined = tuple(torch.cat(v) for v in zip(*open_banks.values()))
    n = len(plan)
    x, y = same_input(combined, data * 3, device)
    truths = [truth(q) for q in data]
    base = combined[1][:, 7].cpu().numpy()
    for j, label in enumerate(open_banks):
        for k, (q, t, a) in enumerate(zip(data, plan, truths)):
            idx = j * n + k
            length = int(x[idx, 1:, 0].sum())
            if not length or (phase != "waiting" and not int(records[t["id"]]["valid"])):
                continue
            res = compare(
                q,
                a,
                x[idx, : length + 1],
                y[idx, :length],
                int(base[idx]),
                label + "-same",
                phase,
                store["actors"],
            )
            store["matched"].append(res)
            if difference is not None and phase == "exam" and label == "spawn":
                for step, f in enumerate(x[idx, 1 : length + 1], 1):
                    r = a[step]
                    difference.writerow(
                        [
                            q["id"],
                            step,
                            int(r[1]),
                            int(r[2]),
                            int(f[2] - base[idx]),
                            r[4],
                            f[4],
                            *map(int, y[idx, step - 1, :6]),
                            *[
                                v
                                for u in range(3)
                                for v in (
                                    r[17 + 12 * u],
                                    f[17 + 12 * u] - base[idx],
                                    r[19 + 12 * u],
                                    f[19 + 12 * u],
                                    r[20 + 12 * u],
                                    f[20 + 12 * u],
                                    r[22 + 12 * u],
                                    f[22 + 12 * u],
                                    r[23 + 12 * u],
                                    f[23 + 12 * u],
                                )
                            ],
                        ]
                    )
    del combined, x, y
    if phase == "waiting":
        return
    # Old and new melee both with and without ForestKeeper. On an unseen
    # spawn the cold variant samples the correlated family independently.
    versions = ["old", "spawn", "calibrated", "old-plain", "spawn-plain"]
    if phase != "exam":
        versions = ["spawn"]
    for mode in versions:
        bank = initial[mode.split("-")[0]]
        if mode.endswith("-plain"):
            bank = tuple(torch.zeros_like(q) if j == 4 else q for j, q in enumerate(bank))
        res = simulate(plan, models, device, version=mode, bank=bank, collect=mode == "spawn")
        origins = bank[1][:, 7].tolist()
        for j, (r, frames, events, shots) in enumerate(res):
            real = records[plan[j]["id"]]
            store["simulation"].append(dict(phase=phase, **r))
            store["coverage"].append(common_data(real, r, mode))
            if r["valid"] and int(real["valid"]) and mode in ("spawn", "calibrated", "old"):
                store["matched"].append(
                    compare(
                        data[j],
                        truths[j],
                        frames,
                        events,
                        origins[j],
                        mode + "-closed",
                        phase,
                        store["actors"],
                    )
                )
            if mode == "spawn":
                # Preserve all 4-frame observations; the frame stream has per-actor physical state.
                packets = []
                for group in shots:
                    packets.append([[int(t) for t in p[:6]] for p in group if p[0]])
                sim_writer.write(
                    portable(
                        dict(
                            phase=phase,
                            id=r["id"],
                            origin=origins[j],
                            frames=frames.tolist(),
                            events=events[:, :10].tolist(),
                            shots=packets,
                        )
                    )
                    + "\n"
                )
        del res
    print(phase, len(plan), "finished through", plan[-1]["id"], flush=True)


def difference_report(rows):
    out = []
    for k, v in group(rows, "phase", "mode", "seed"):
        q = [x for x in v if x["eligible"]]
        m = Counter((bool(x["real_coverage"]), bool(x["sim_coverage"])) for x in q)
        out.append(
            k
            | dict(
                n=len(v),
                paired=len(q),
                both=m[True, True],
                extra=m[False, True],
                lost=m[True, False],
                neither=m[False, False],
                seen_live=sum(x["real_coverage"] for x in q),
                seen_sim=sum(x["sim_coverage"] for x in q),
            )
        )
    return out


def match_report(store, dest):
    for k in store:
        csvout(dest / (k + ".csv"), store[k])
    csvout(dest / "coverage-matrix.csv", difference_report(store["coverage"]))
    actor = []
    for k, part in group(store["actors"], "phase", "variant", "seed", "goal"):
        if not part:
            continue
        count = sum(q["ticks"] for q in part)
        vals = dict(
            ticks=count,
            mean_position_error=round(sum(q["dx_sum"] for q in part) / max(1, count) / 1000, 6),
            wind_error=round(sum(q["wind_error"] for q in part) / max(1, count), 6),
            face_error=round(sum(q["direction_error"] for q in part) / max(1, count), 6),
        )
        for kind in (
            "wind",
            "lock",
            "turn",
            "interrupted",
            "strike",
            "contact",
            "received",
            "reengage",
        ):
            v = {
                key: sum(q[kind + "_" + key] for q in part)
                for key in ("tp", "fn", "fp", "abs", "shift")
            }
            actor.append(
                k
                | vals
                | dict(
                    event=kind,
                    **v,
                    mae=v["abs"] / v["tp"] if v["tp"] else None,
                    f1=2 * v["tp"] / max(1, 2 * v["tp"] + v["fn"] + v["fp"]),
                )
            )
    csvout(dest / "event-alignment.csv", actor)
    totals = []
    for k, rows in group(store["matched"], "phase", "variant", "seed"):
        q = k | {
            name: sum(t[name] for t in rows)
            for name in (
                "length",
                "dx_sum",
                "coverage_live",
                "coverage_sim",
                "overlap",
                "fire_match",
                "fire_missing",
                "fire_extra",
                "fire_error",
                "launch_count",
                "contacts",
                "keeper",
            )
        }
        for label in ("live", "sim"):
            values = [gap for r in rows for gap in r[label + "_gaps"]]
            q[label + "_n"] = len(values)
            for n in (10, 50, 90):
                q[f"{label}_p{n}"] = float(np.percentile(values, n)) if values else None
        totals.append(q)
    csvout(dest / "time-alignment.csv", totals)


def compact_replay(device, dest, limit=80):
    if device == "cpu":
        torch.set_num_threads(2)
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    models = branch(device)
    stats = defaultdict(list)
    refs = {(x["phase"], int(x["id"])): x for x in csvread(dest / "episodes.csv")}
    with (
        gzip.open(
            dest / "sim.jsonl.gz", "wt", encoding="utf8", compresslevel=3, newline="\n"
        ) as log,
        gzip.open(dest / "frame-pairs.csv.gz", "wt", encoding="utf-8-sig", newline="") as f,
    ):
        matrix = csv.writer(f)
        matrix.writerow(
            "id tick key live_x sim_x live_hp sim_hp launch_L launch_R overflow contacts evaded damage".split()
            + [
                a + "_" + b
                for a in "ABC"
                for b in "x sx age sage face sface cast scast contact scontact".split()
            ]
        )
        for phase in ("exam", "supplement", "timing"):
            if not (OUT / phase / "session.json").exists():
                continue
            records = read(OUT / phase / "session.json")["trials"]
            subset = (q for q in stream(dest / "live.jsonl.gz") if q["phase"] == phase)
            while block := list(islice(subset, limit)):
                plan = [stream_plan(r, records[r["id"]]) for r in block]
                selected = list(range(len(block)))
                if not selected:
                    continue
                run_group(
                    [plan[j] for j in selected],
                    [block[j] for j in selected],
                    {r["id"]: refs[phase, r["id"]] for r in block},
                    models,
                    device,
                    stats,
                    phase,
                    log,
                    matrix,
                )
                del plan, block
                gc.collect()
    plan, data = passive()
    run_group(plan, data, None, models, device, stats, "waiting")
    match_report(stats, dest)
    print(
        "synchronized",
        device,
        "maximum batch",
        limit,
        "peak allocated MiB",
        torch.cuda.max_memory_allocated() / 2**20 if device == "cuda" else None,
        flush=True,
    )
