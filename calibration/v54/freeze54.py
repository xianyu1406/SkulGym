from common54 import *


def order(cases, modes, reps, seed):
    rng = random.Random(seed)
    out = []
    for i in range(reps):
        rows = [q | dict(rep=i + 1, arm=a) for q in cases for a in modes]
        rng.shuffle(rows)
        out += rows
    return out


def freeze(name, plan, paths, notes):
    out = OUT / (name + "-lock.json")
    if out.exists() or (OUT / name).exists():
        raise FileExistsError(name)
    seq = OUT / (name + "-order.json")
    write(seq, plan)
    model = [
        ROOT / k
        for k in (
            "reports-v5/model/actor.npz",
            "reports-v5/model/agent.pt",
            "reports-v5.2/model/selected.npz",
            "reports-v5.3/model/guard.npz",
            "calibration/v4live/bin/SkulGym.dll",
            "calibration/v53/threat53.py",
            "calibration/v53/coast53.py",
            "calibration/v52/pilot52.py",
            "calibration/v52/score52.py",
            "src/skulgym/duel/signals.py",
        )
    ]
    core = [
        ROOT / "calibration/v54" / (k + ".py")
        for k in ("common54", "capture54", "live54", "screen54", "freeze54")
    ]
    files = manifest([seq, *model, *core, *paths])
    write(
        out,
        dict(
            phase=name,
            n=len(plan),
            time=now(),
            modes=sorted(set(q["arm"] for q in plan)),
            notes=notes,
            criteria="No retake. First three immutable targets unless navigation-only. All positive health loss counted. Initial defeat, timeout, sensor failure and binding errors are failures. Repeats paired only by common prefix.",
            files=files,
        ),
    )
    verify(files)
    print(name, len(plan), sha(out), files["reports-v5/model/actor.npz"])


def signature(t, folder):
    data = stream(folder / t["file"])
    spawn = next(data)["state"]
    s = spawn
    for r in data:
        if r["kind"] != "prep":
            break
        s = r["state"]
    cluster = (
        s["map"],
        round(10 * (s["x"] - spawn["x"])),
        round(s["footY"] * 5),
        s["facing"],
        round(14 * s["dashCd"]),
        s["motionClip"],
        round(abs(s["vx"])),
        tuple(
            (
                q["kind"],
                round(q["dx"] * 3),
                round(q["dy"]),
                round(q["hp"] / 5),
                q["face"],
                round(q["age"] * 20),
            )
            for q in entities(s)[:3]
        ),
    )
    return str(cluster)


def choose(dest):
    old = set()
    used = set()
    for v, phase in [(V53, "screen"), (V53, "coastscreen"), (V52, "screen"), (V52, "dev")]:
        for t in read(v / phase / "session.json")["trials"]:
            old.add(signature(t, v / phase))
            used.add(digest(t["keys"]))
    check_list = []
    eligible = []
    for t in sorted(refphase("screen"), key=lambda r: r["name"]):
        k = signature(t, OUT / "screen")
        keep = t["status"] == "ready" and k not in old and t["hash"] not in used
        check_list.append(
            dict(name=t["name"], status=t["status"], hash=t["hash"], cluster=k, eligible=keep)
        )
        if keep:
            old.add(k)
            used.add(t["hash"])
            eligible.append(t)
    csvout(dest / "eligibility.csv", check_list)
    return eligible


def take_cases(eligible, which, goals):
    candidates = {q["name"]: q for q in read(OUT / "screen-order.json")}
    a = [r for r in eligible if r["panel"] == which]
    keep = []
    for z, g, n in goals:
        select = [q for q in a if q["seed"] == z and q["group"] == g and q not in keep]
        if g == "finish":
            select.sort(key=lambda q: min(q["hp"]))
        keep += select[:n]
    needed = sum(t[-1] for t in goals)
    keep += [r for r in a if r not in keep][: needed - len(keep)]
    assert len(keep) == needed
    return [candidates[t["name"]] for t in keep]


A = [
    (17, "natural", 7),
    (17, "ledge", 3),
    (17, "cooldown", 2),
    (17, "overlap", 2),
    (694, "melee", 6),
]
B = [
    (6, "approach", 3),
    (6, "close", 3),
    (6, "dash", 3),
    (6, "finish", 3),
    (17, "upper", 4),
    (694, "melee", 2),
    (694, "finish", 2),
]


def design():
    eligible = choose(OUT)
    for v, groups in [("A", A), ("B", B)]:
        subset = take_cases(eligible, v, groups)
        print(v, [x["name"] for x in subset], Counter(t["seed"] for t in subset))
        write(CFG / (v + ".json"), subset)
    a = read(CFG / "A.json")
    freeze(
        "A",
        order(a, ["rule", "rule_hold", "neural", "neural_hold", "urgent"], 3, 54101),
        [
            CFG / "A.json",
            OUT / "screen/session.json",
            OUT / "eligibility.csv",
            *[ROOT / "calibration/v54" / (n + ".py") for n in ("cap54", "defense54", "recheckA")],
        ],
        "Compare one hold per risk window, no consecutive holds. First 720 ticks. First triple, safety, all damage, time and recovery after proposed attack. Earliest geometry only; new samples.",
    )


if __name__ == "__main__":
    design()
