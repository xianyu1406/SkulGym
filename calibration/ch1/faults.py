"""Post-hoc failure classification. Never feed recorded locations back to the actor."""

from basech import *
from statistics import median


def tools(name):
    dest = LOG / "faults" / name
    if (dest / "failure-index.csv").exists():
        raise FileExistsError(dest)
    dest.mkdir(parents=True, exist_ok=True)
    scores = LOG / "results" / name
    ep = csvread(scores / "episodes.csv")
    by_id = defaultdict(list)
    for r in csvread(scores / "rooms.csv"):
        by_id[int(r["id"])].append(r)
    ids = [v for v in ep if not int(v["success"])]
    loss_per = Counter()
    for q in csvread(scores / "contacts.csv"):
        key = (
            int(q["id"]),
            q["origin"],
            q["channel"],
            q["uid"] if q["origin"] == "unbound" else q["origin"],
        )
        loss_per[key] += float(q["damage"])
    adjustment = []
    land = defaultdict(list)
    if (scores / "landings.csv").exists():
        for x in csvread(scores / "landings.csv"):
            land[int(x["id"])].append(x)
    for r in ids:
        i = int(r["id"])
        item = runs(name)[i]
        info = by_id[i]
        meta = dict(
            phase=name,
            id=i,
            arm=r["arm"],
            seed=r["seed"],
            start=r["room"],
            panel=r["panel"],
            status=r["status"],
            outcome=r["failure"],
        )
        if not info:
            adjustment.append(meta | dict(category="technical", message=r.get("error", "")))
            continue
        last = info[-1]
        n = int(r["frames"])
        time0 = max(int(last["begin"]), n - 720)
        times = []
        series = []
        moves = Counter()
        directions = []
        last_dir = 0
        atoms = set()
        spends = 0
        lost = 0
        upper = lower = 0
        for e in stream(batch(name) / item["file"]):
            if e["kind"] in ("spawn", "frame"):
                state = e["state"]
                continue
            if e["kind"] != "decision" or int(e["t"]) < time0:
                continue
            tick = e["t"]
            times.append(tick)
            moves[e["nav"]] += 1
            direction = (e["code"] % 3) if e["code"] < 18 else 0
            if direction:
                if last_dir and last_dir != direction:
                    directions.append(tick)
                last_dir = direction
            pt = state["footX"], state["footY"]
            target = (e.get("path") or {}).get("destination")
            if target:
                upper += target[1] > pt[1] + 1.45
                lower += target[1] < pt[1] - 1.45
            series.append(pt)
            if state["grounded"]:
                atoms.add((round(pt[0] / 1.5), round(pt[1])))
        if not series:
            continue
        length = sum(math.dist(a, b) for a, b in zip(series, series[1:]))
        net = math.dist(series[0], series[-1])
        extent = [max(k) - min(k) for k in zip(*series)]
        repeats = Counter((round(v[0]), round(v[1])) for v in series)
        cost = [(k[1:], value) for k, value in loss_per.items() if k[0] == i]
        source, hp = max(cost, key=lambda x: x[1], default=(("none", "", ""), 0))
        labels = Counter(t["call"] for t in land[i] if int(t["t"]) >= time0)
        if r["failure"] == "continuity":
            category = "transition / payout"
        elif r["failure"] == "death":
            category = (
                "external / multiple contacts" if source[0] == "unbound" else "combat / survival"
            )
        elif last["active"] in ("gate", "reward", "quiet") and not int(last["remaining"]):
            category = "completion / latency" if not int(last["stall"]) else "after combat / path"
        elif max(extent) < 1.25 or net < 2.2 and length > 7 and len(atoms) < 4:
            category = "local loop"
        elif len(directions) >= 5 and not int(last["stall"]):
            category = "fight / duration"
        elif int(last["stall"]):
            category = "unexplored path"
        else:
            category = "time / other"
        adjustment.append(
            meta
            | dict(
                category=category,
                map=last["map"],
                level=last["level"],
                frames=n,
                final_hp=r["hp"],
                last_contact=last["last_output"],
                last_foes=last["remaining"],
                terminal=last["active"],
                sampled_from=time0,
                longest_pause=r.get("gap"),
                moved=round(length, 3),
                net=round(net, 3),
                span_x=round(extent[0], 3),
                span_y=round(extent[1], 3),
                ground_cells=len(atoms),
                direction_changes=len(directions),
                uphill=upper,
                downhill=lower,
                main_nav=moves.most_common(1)[0][0],
                motion=typed(dict(moves)),
                dominant=source[0],
                style=source[1],
                same_actor=source[2],
                dominant_hp=hp,
                total_hp=r["loss"],
                episode_restoration=r["heal"],
                safe_after=labels["safe_progress"],
                no_progress=labels["no_progress"],
                unknown=labels["unknown"],
                hit_following=labels["loss"],
            )
        )
    assert len(adjustment) == len(ids)
    if adjustment:
        csvout(dest / "failure-index.csv", adjustment)
    for groupname, d in group(adjustment, "arm"):
        print(groupname["arm"], dict(Counter(q["category"] for q in d)))


if __name__ == "__main__":
    for n in sys.argv[1:]:
        tools(n)
