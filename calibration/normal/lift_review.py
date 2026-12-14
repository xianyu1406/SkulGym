"""Measure both forms without treating a phase name as an impact.
Keep direct receipts with shield and evasion flags.
"""

from basech import *
from collections import deque, defaultdict


def analyze(n, i):
    v = runs(n, False)[i]
    file = batch(n) / v["file"]
    assert sha(file) == v["sha256"]
    room = next(x for x in v["regions"] if "AwakenLeiana" in x["actor_types"])
    z = []
    prior = None
    t = 0
    dash = -99
    command = None
    with gzip.open(file, "rb") as f:
        for row in f:
            if row.startswith(b'{"kind":"decision"'):
                if t >= room["start"]:
                    command = json.loads(row)
                continue
            if not row.startswith(b'{"kind":"frame"'):
                continue
            t += 1
            if t < room["start"]:
                continue
            if t > room["end"]:
                break
            e = json.loads(row)
            s = e["state"]
            if e["dash"]:
                dash = t - 1
            if e["ledger"]["contacts"] and prior:
                for h in e["ledger"]["contacts"]:
                    a = next((j for j in entities(prior) if j["uid"] == h["uid"]), None)
                    if (
                        not a
                        or a["age"] is None
                        or not (h["damage"] or h["absorbed"] or h["evaded"])
                    ):
                        continue
                    if a["clip"] not in (
                        "RisingPierce",
                        "RisingPierce_Ready",
                        "Meteor_Ground_Landing",
                        "TwinMeteor_Attack",
                        "RushC",
                        "Rush_End",
                    ):
                        continue
                    z.append(
                        dict(
                            name=n,
                            trial=i,
                            t=t,
                            phase=a["clip"],
                            kind=a["kind"],
                            actor=a["uid"],
                            progress=a["age"],
                            loss=h["damage"],
                            barrier=h["absorbed"],
                            evaded=h["evaded"],
                            move=h["move"],
                            shot=h["shot"],
                            dx=round(a["dx"], 3),
                            dy=round(a["dy"], 3),
                            vy=prior["vy"],
                            state=prior["motionClip"],
                            dash_age=t - dash,
                            ready=prior["dashReady"],
                            nav=command["nav"],
                            ground=prior["grounded"],
                        )
                    )
            prior = s
    return z


if __name__ == "__main__":
    dest = LOG / "duels" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    table = []
    for q in sys.argv[2:]:
        n, i = q.split("/")
        table += analyze(n, int(i))
    csvout(dest / "contacts.csv", table)
    stats = defaultdict(list)
    for v in table:
        if v["phase"] == "RisingPierce":
            kind = "Awaken" if v["kind"] == "AwakenLeiana" else "normal"
            stats[kind, round(v["progress"] * (42 if kind == "Awaken" else 120))].append(v)
    for k, data in sorted(stats.items()):
        print(
            k,
            len(data),
            sum(v["loss"] for v in data),
            sum(v["evaded"] for v in data),
            round(max(abs(q["dx"]) for q in data), 2),
            [v["dash_age"] for v in data if v["loss"]][:5],
        )
