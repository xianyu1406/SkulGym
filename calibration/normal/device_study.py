"""Separate real device sightings, geometric launches, and unexplained impacts.
Match by instance where possible. A geometric neighbor is a hypothesis only.
"""

from basech import *
from inspectch import sample
from collections import Counter, defaultdict, deque


def inspect(n, i, label):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert sha(f) == v["sha256"]
    dest = LOG / "devices" / n / str(i) / label
    dest.mkdir(exist_ok=False, parents=True)
    seal(
        dest / "plan.json",
        dict(
            n=n,
            i=i,
            raw=v["sha256"],
            tool=sha(Path(__file__)),
            scope="all current visible marks, instantaneous launches, unknown-source hits, every mechanism prompt including rejects",
        ),
    )
    last = []
    triggers = []
    marks = {}
    contacts = []
    diagnosis = Counter()
    observed = set()
    used = []
    launches = []
    votes = Counter()
    seen = Counter()
    previous = None
    for t, s, d, e in sample(n, i, None):
        if s["room"] != previous:
            observed = set()
            last = []
            previous = s["room"]
        observed.update(s["enemyIds"])
        if s.get("mechanismReadFailed"):
            diagnosis["sensor_errors"] += 1
        if s.get("visibleMechanisms"):
            last = []
            for m in s["visibleMechanisms"]:
                tag = (s["room"], m["id"], m["role"], m["label"])
                if tag not in marks:
                    marks[tag] = dict(
                        room=s["room"],
                        chapter=s["chapter"],
                        uid=m["id"],
                        role=m["role"],
                        label=m["label"],
                        first=t,
                        until=t,
                        count=0,
                        x0=m["left"],
                        x1=m["right"],
                        y0=m["bottom"],
                        y1=m["top"],
                        centerx=(m["left"] + m["right"]) / 2,
                        centery=(m["bottom"] + m["top"]) / 2,
                        offset=0,
                    )
                row = marks[tag]
                row["until"] = t
                row["count"] += 1
                row["offset"] = max(
                    row["offset"],
                    abs(row["centerx"] - (m["left"] + m["right"]) / 2)
                    + abs(row["centery"] - (m["bottom"] + m["top"]) / 2),
                )
                last.append((t, m))
                seen[m["role"]] += 1
        if t == d["t"]:
            if any(
                name in d["nav"]
                for name in (
                    "pad",
                    "spring",
                    "underhang",
                    "clearance",
                    "volume",
                    "mechanism",
                    "device",
                )
            ):
                votes[d["nav"]] += 1
            for u in obj(s):
                if not u["popup"] or u["gate"]:
                    continue
                if (
                    u["category"]
                    in ("InteractionInvoker", "PressInteractionInvoker", "Lever", "Arachne")
                    or e["key"] == 98
                ):
                    token = (s["room"], u["category"], u["name"], t // 36)
                    if token not in used or e["key"] == 98:
                        triggers.append(
                            dict(
                                t=t,
                                room=s["room"],
                                kind=u["category"],
                                name=u["name"],
                                in_range=bool(u["interactive"]),
                                action=d["code"],
                                pressed=e["key"],
                                nav=d["nav"],
                                blocked=e["state"]["blocked"],
                            )
                        )
                        used.append(token)
        if not e["transition"] and s["vy"] < 5 and e["state"]["vy"] >= 18:
            launches.append(
                dict(
                    t=t + 1,
                    room=s["room"],
                    x=s["footX"],
                    y=s["footY"],
                    speed=e["state"]["vy"],
                    action=d["nav"],
                )
            )
        for q in e["ledger"]["contacts"]:
            if q["uid"] in observed or not (q["damage"] or q["absorbed"] or q["evaded"]):
                continue
            x = q["event_x"]
            y = q["event_y"]

            def distance(m):
                return max(m["left"] - x, x - m["right"], 0) + max(m["bottom"] - y, y - m["top"], 0)

            candidates = sorted(
                [v for ts, v in last if t - ts <= 8 and distance(v) < 2.5], key=distance
            )
            label0 = [(m["role"], m["label"], round(distance(m), 2)) for m in candidates[:4]]
            contacts.append(
                dict(
                    t=t + 1,
                    room=s["room"],
                    uid=q["uid"],
                    move=q["move"],
                    shot=q["shot"],
                    type=q["channel"],
                    amount=q["damage"],
                    shield=q["absorbed"],
                    avoided=int(q["evaded"]),
                    nav=d["nav"],
                    action=d["code"],
                    x=s["footX"],
                    y=s["footY"],
                    event_x=x,
                    event_y=y,
                    vx=s["vx"],
                    vy=s["vy"],
                    head=s["rays"][4],
                    floor=s["rays"][12],
                    nearby=typed(label0),
                )
            )
            diagnosis["unbound_loss"] += q["damage"]
    for data, what in (
        (triggers, "prompts"),
        (list(marks.values()), "visual"),
        (contacts, "unattributed"),
        (launches, "launches"),
    ):
        if data:
            csvout(dest / (what + ".csv"), data)
    summary = dict(
        observed=seen,
        unmatched=diagnosis,
        proposals=votes,
        raw_frames=v["frames"],
        triggers=len(triggers),
        launches=len(launches),
    )
    seal(dest / "report.json", summary)
    print(n, i, typed(summary))


if __name__ == "__main__":
    inspect(sys.argv[1], int(sys.argv[2]), sys.argv[3])
