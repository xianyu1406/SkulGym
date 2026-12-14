"""Timing candidates from prior observed physical contacts. Inputs are
always pre-action state. No episode-specific clock or room feature exported.
"""

from basech import *
from collections import Counter, defaultdict
from statistics import median
import math


def read_pairs(source):
    f = ROOT / source["source"]
    assert sha(f) == source["sha"]
    v = read(f.parent / "session.json")["trials"][source["i"]]
    rooms = {q["room"] for q in v["regions"] if q["kind"] == "combat"}
    events = []
    with gzip.open(f, "rb") as fp:
        old = s0 = s1 = None
        for l in fp:
            if not l.startswith(b'{"kind":"frame"'):
                continue
            if b'"contacts":[{' in l and s0 is not None:
                e = json.loads(l)
                s = json.loads(s1)["state"]
                if s["room"] in rooms and not e["transition"]:
                    previous = json.loads(s0)["state"]
                    q0 = {z["uid"]: z for z in entities(previous)}
                    q1 = {z["uid"]: z for z in entities(s)}
                    for h in e["ledger"]["contacts"]:
                        if not (h["damage"] or h["evaded"] or h["absorbed"]):
                            continue
                        if h["shot"] or h["uid"] not in q0 or h["uid"] not in q1:
                            continue
                        a = q1[h["uid"]]
                        b = q0[h["uid"]]
                        if a["kind"] == "Unspecified" or not a["clip"] or a["clip"] != b["clip"]:
                            continue
                        if a["age"] is None or b["age"] is None:
                            continue
                        if a["age"] <= b["age"] or not 0 <= a["age"] <= 1.15:
                            continue
                        rate = 1 / (a["age"] - b["age"])
                        if not 6 <= rate <= 600:
                            continue
                        events.append(
                            dict(
                                tag=a["kind"] + "/" + a["clip"],
                                damage=h["damage"],
                                shield=h["absorbed"],
                                blocked=int(h["evaded"]),
                                type=h["channel"],
                                seq=s["frame"] + 1,
                                origin=source["n"] + "/" + str(source["i"]),
                                uid=h["uid"],
                                rate=round(rate, 2),
                                phase=round(a["age"] * rate),
                                dx=round(-a["dx"] * a["face"], 3),
                                dy=round(a["dy"], 3),
                            )
                        )
            s0, s1 = s1, l
    return events


def clusters(records):
    by = defaultdict(list)
    for row in records:
        by[row["tag"]].append(row)
    forms = []
    for tag, sequence in by.items():
        rate = median(x["rate"] for x in sequence)
        core = [x for x in sequence if abs(x["rate"] - rate) < 0.035 * rate]
        groups = []
        for item in sorted(core, key=lambda x: x["phase"]):
            if not groups or item["phase"] - groups[-1][0]["phase"] > 7:
                groups.append([item])
            else:
                groups[-1].append(item)
        for rows in groups:
            if len(rows) < 2:
                continue
            radius = np.array([abs(r["dx"]) for r in rows])
            height = np.array([abs(r["dy"]) for r in rows])
            phases = [r["phase"] for r in rows]
            costs = [r["damage"] + r["shield"] for r in rows if not r["blocked"]]
            forms.append(
                dict(
                    tag=tag,
                    rate=round(rate, 2),
                    n=len(rows),
                    support=len({r["origin"] for r in rows}),
                    first=min(phases),
                    last=max(phases),
                    typical=round(median(phases)),
                    radius=round(float(np.quantile(radius, 0.90)), 2),
                    height=round(float(np.quantile(height, 0.90)), 2),
                    back=sum(r["dx"] < -0.32 for r in rows),
                    loss=sum(r["damage"] for r in rows),
                    cost=median(costs) if costs else 0,
                )
            )
    return sorted(forms, key=lambda q: -q["loss"])


if __name__ == "__main__":
    target = LOG / "timings" / sys.argv[1]
    target.mkdir(parents=True, exist_ok=False)
    origin = LOG / "cast/cast02"
    groups = read(origin / "plan.json")["roles"]
    roster = [
        z
        for z in read(origin / "summary.json")
        if z["fold"] in groups["train"] and z["n"].startswith("n")
    ]
    seal(
        target / "plan.json",
        dict(
            roster=roster,
            code=sha(Path(__file__)),
            usage="candidate elapsed times on previous training trajectories, future labels never used at inference",
        ),
    )
    allrows = []
    for r in roster:
        data = read_pairs(r)
        seal(target / (r["n"] + "-" + str(r["i"]) + ".json"), data)
        allrows.extend(data)
    forms = clusters(allrows)
    csvout(target / "phases.csv", forms)
    print(len(roster), len(allrows), len(forms))
    for row in forms[:18]:
        print(
            row["tag"],
            row["rate"],
            row["first"],
            row["last"],
            row["n"],
            row["support"],
            row["loss"],
        )
