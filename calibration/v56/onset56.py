"""Paired actions and real 90-tick follow-ups. A shared seed is not a shared trajectory."""

from common56 import *


def measure(tables, dest):
    def read_trace(r):
        with gzip.open(
            dest / "frames" / ("%s-%04d.csv.gz" % (r["phase"], r["id"])), "rt", encoding="utf8"
        ) as g:
            return list(csv.DictReader(g))

    order = {(q["phase"], q["id"], q["t"]): q for q in tables["intents"]}
    starts = []
    actions = []
    for key, part in group(tables["episodes"], "phase", "seed"):
        data = {q["arm"]: read_trace(q) for q in part}
        for x, y in [("A", "B"), ("A", "C"), ("A", "D"), ("B", "D"), ("C", "D")]:
            if x not in data or y not in data:
                continue
            a = data[x]
            b = data[y]
            k = next((i for i, (q, r) in enumerate(zip(a, b)) if q["key"] != r["key"]), None)
            step = next(
                (i for i, (q, r) in enumerate(zip(a, b)) if q["signature"] != r["signature"]), None
            )
            starts.append(
                key
                | dict(
                    ref=x,
                    arm=y,
                    start=part[0]["start"],
                    first_key=k,
                    first_observation=step,
                    same_visible_prefix=int(k is not None and (step is None or step > k)),
                    key_a=a[k]["key"] if k is not None else None,
                    key_b=b[k]["key"] if k is not None else None,
                    nav_a=a[k]["route"] if k is not None else None,
                    nav_b=b[k]["route"] if k is not None else None,
                )
            )
        for q in part:
            trace = data[q["arm"]]
            next_ok = -1
            for i, row in enumerate(trace):
                if i != int(row["request"]) or i < next_ok:
                    continue
                active = order.get((q["phase"], q["id"], i))
                if not active or not active["risk_change"]:
                    continue
                window = [r for r in trace[i : i + 90] if r["level"] == row["level"]]
                landed = next((r for r in window[1:] if r["airborne"] == "0"), None)
                next_ok = i + 90
                actions.append(
                    key
                    | dict(
                        id=q["id"],
                        arm=q["arm"],
                        room=active["room"],
                        t=i,
                        action=active["intervention"],
                        from_key=active["before"],
                        to_key=active["after"],
                        received=active["received"],
                        observed=len(window),
                        hp90=sum(float(r["hp_loss"]) for r in window),
                        first_ground=int(landed["t"]) - i if landed else None,
                        landing_x=landed["x"] if landed else None,
                        landing_y=landed["y"] if landed else None,
                        exit_or_death_early=int(len(window) < 90),
                        alive90=int(len(window) == 90 and float(window[-1]["hp"]) > 0),
                        outgoing=sum(float(r["outgoing"]) for r in window),
                        distance=round(
                            math.hypot(
                                float(window[-1]["x"]) - active["x"],
                                float(window[-1]["y"]) - active["y"],
                            ),
                            4,
                        ),
                    )
                )
    csvout(dest / "first-divergence.csv", starts)
    csvout(dest / "follow90.csv", actions)
