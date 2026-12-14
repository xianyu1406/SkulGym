"""Summary of completed and independently locked cohorts. Read-only."""

from basech import *
from grade import report


def panel_list():
    rows = []
    for p in sorted(ORDER.glob("*.json")):
        n = p.stem
        s = read(p)
        d = LOG / "results" / n
        if not (d / "evidence.json").is_file():
            continue
        db = getdata(n)
        assert len(s["plan"]) == len(db["trials"]) and sha(p) == db["lock"]
        for r in csvread(d / "panel.csv"):
            rows.append(
                r
                | dict(
                    name=n,
                    purpose=s["kind"],
                    opened=db["started"],
                    seal=db["lock"],
                    finished=db["finished"],
                )
            )
    return sorted(rows, key=lambda f: (f["opened"], f["panel"], f["arm"]))


def counts(n):
    path = LOG / "results" / n
    h = Counter()
    for r in csvread(path / "landings.csv"):
        h[r["call"]] += 1
    return dict(h)


def rollup(rows):
    totals = Counter()
    for r in rows:
        for k in [
            "success",
            "n",
            "death",
            "timeout",
            "stall",
            "loss",
            "heal",
            "shield",
            "overflow",
            "residual_abs",
            "rewards",
            "miss",
            "skips",
            "retained",
            "technical",
            "rooms",
        ]:
            totals[k] += int(float(r[k] or 0))
    return dict(totals)


def selection_rows():
    rows = []
    panels = []
    for p in sorted(ORDER.glob("*.json")):
        s = read(p)
        n = s["name"]
        f = LOG / "results" / n
        if not (f / "selection.json").exists():
            continue
        win = read(f / "selection.json")
        all_cases = csvread(f / "episodes.csv")
        for cohort, subset in group(all_cases, "seed", "room"):
            panel = {"name": n, "room": cohort["room"], "seed": cohort["seed"]}
            for v in subset:
                panel[v["arm"]] = int(v["success"])
            panels.append(panel)
        for arm in win["choices"]:
            rows.append(
                dict(
                    version=n,
                    method=arm["arm"],
                    chosen=arm["arm"] == win["winner"],
                    coverage=arm["rank"][0],
                    rank=typed(arm["rank"]),
                )
                | arm["observations"]
            )
    return rows, panels


def pair_table(name):
    path = LOG / "results" / name
    if not (path / "paired.csv").exists():
        return []
    rows = csvread(path / "paired.csv")
    return [
        tags
        | dict(
            n=len(part),
            gain=sum(q["A"] == "0" and q["candidate"] == "1" for q in part),
            regress=sum(q["A"] == "1" and q["candidate"] == "0" for q in part),
            both=sum(q["A"] == "1" and q["candidate"] == "1" for q in part),
            none=sum(q["A"] == "0" and q["candidate"] == "0" for q in part),
            initial=sum(q["signature"] == "True" for q in part),
            roster=sum(q["roster"] == "True" for q in part),
        )
        for tags, part in group(rows, "panel", "arm")
    ]


def joined(names):
    result = []
    for name in names:
        v = read(lockfile(name))
        if v["kind"] != "gate":
            continue
        hist = v["exposure"]
        for a in csvread(LOG / "results" / name / "layouts.csv"):
            k = a["room"]
            result.append(
                dict(
                    phase=name,
                    history="earlier control"
                    if k in hist["previous"]
                    else (
                        "earlier records"
                        if k in hist["earlier"]
                        else "not located in examined earlier logs"
                    ),
                    chapter_control="used for combat"
                    if k in hist["development"]
                    else (
                        "control probe only"
                        if k in hist["handoff"]
                        else "not previously controlled"
                    ),
                )
                | a
            )
    return result


def pack(stamp):
    folder = LOG / "summaries" / stamp
    folder.mkdir(parents=True, exist_ok=False)
    groups = panel_list()
    names = list(dict.fromkeys(row["name"] for row in groups))
    out = dict(groups=groups, layouts=joined(names))
    out["candidate"], out["development"] = selection_rows()
    out["pairs"] = [dict(name=n) | z for n in names for z in pair_table(n)]
    out["landings"] = [
        dict(name=n) | counts(n) for n in names if (LOG / "results" / n / "landings.csv").is_file()
    ]
    for table, rows in out.items():
        if rows:
            csvout(folder / (table + ".csv"), rows)
    total = {n: rollup(rr) for n, rr in ((k["purpose"], v) for k, v in group(groups, "purpose"))}
    write(folder / "totals.json", total)
    print(typed(total))


if __name__ == "__main__":
    pack(sys.argv[1])
