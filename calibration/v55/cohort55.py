"""Membership uses ingress identity and order only. Development has no pass-rate peek."""

from plans55 import *

SURVEYS = ("census", "census2", "census3")
HOLD = ("02", "10", "18", "27")
OLD = ("16", "17", "25")


def split():
    rows = [t for p in SURVEYS for t in trials(p)]
    assert len({t["seed"] for t in rows}) == len(rows) == 393
    assert not {t["seed"] for t in rows} & {
        int(q["seed"]) for q in csvread(OUT / "previous-seeds.csv")
    }

    def grab(group, start, count):
        cases = []
        for kind in group:
            a = [(t["seed"], t["map"]) for t in rows if t["map"] == kind + "(Clone)"][
                start : start + count
            ]
            assert len(a) == count
            cases += a
        return cases

    held = grab(HOLD, 0, 5)
    reg = grab(OLD, 0, 2)
    trials2 = grab(HOLD, 5, 1) + grab(("02", "18", "27"), 6, 1) + grab(OLD, 2, 1)
    dev = grab(("25",), 3, 2)
    allrows = held + reg + trials2 + dev
    assert len(set(allrows)) == len(allrows)
    return dict(single=held, known=reg, chain=trials2, dev=dev)


def assets():
    return [CFG / f for f in ["cohorts.json", "profiles.json", "student.npz", "critic.npz"]] + [
        OUT / "learning/selection.json",
        ROOT / "src/skulgym/tactics/utility.py",
        ROOT / "src/skulgym/duel/signals.py",
        ROOT / "calibration/v53/threat53.py",
        ROOT / "calibration/v54/controls54.py",
        ROOT / "calibration/v54/adjust54.py",
        ROOT / "calibration/v54/evidence54.py",
    ]


def experiments():
    return [("D0", 2), ("D1", 0)]


def profiles():
    # Only the designated development room. Contact timing guides a shared emergency head.
    data = []
    for group_name, i in experiments():
        t = trials(group_name)[i]
        assert t["map"] == "25(Clone)"
        previous = {}
        for r in stream(OUT / group_name / t["file"]):
            if r["kind"] != "frame":
                continue
            s = r["state"]
            for a in entities(s):
                key = a["uid"]
                old = previous.get(key)
                previous[key] = a
                if (
                    not old
                    or old["clip"] != a["clip"]
                    or not a["clip"].startswith("Attack")
                    or a["age"] <= old["age"]
                ):
                    continue
                if any(
                    u == key and not shot and (hp or evaded)
                    for u, hp, m, shot, kind, evaded, immune in r["incoming"]
                ):
                    data.append(
                        dict(
                            group=group_name,
                            actor=a["kind"],
                            clip=a["clip"],
                            dx=abs(a["dx"]),
                            dy=abs(a["dy"]),
                            progress=a["age"],
                            period=round(1 / (a["age"] - old["age"])),
                        )
                    )
    moves = {}
    for meta, rows in group(data, "actor", "clip"):
        if len(rows) < 2:
            continue
        moves[meta["actor"] + "/" + meta["clip"]] = dict(
            n=len(rows),
            period=int(np.median([q["period"] for q in rows])),
            progress=float(np.median([q["progress"] for q in rows])),
            dx=max(1.95, round(max(q["dx"] for q in rows) + 0.55, 3)),
            dy=max(1.25, round(max(q["dy"] for q in rows) + 0.5, 3)),
        )
    return data, moves


def prepare():
    if (CFG / "cohorts.json").exists():
        raise FileExistsError
    write(CFG / "cohorts.json", split())
    data, params = profiles()
    csvout(CFG / "profiles.csv", data)
    write(CFG / "profiles.json", params)
    print(params)


if __name__ == "__main__":
    prepare()
