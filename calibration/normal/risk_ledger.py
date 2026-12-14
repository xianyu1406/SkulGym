"""Explain clustered impacts without declaring a counterfactual save.
All rows are pre-decision observations joined to the following four game inputs.
"""

from basech import *
from inspectch import sample
from collections import Counter, deque


def compile(n, i):
    tr = runs(n, False)[i]
    assert tr["sha256"] == sha(batch(n) / tr["file"])
    zones = {q["room"]: q["kind"] for q in tr["regions"]}
    selected = []
    current = None
    previous = -100
    recent = deque(maxlen=10)
    for t, s, d, e in sample(n, i, None):
        if t == d["t"]:
            current = None
            if d["task"] not in ("fight", "boss") or e["transition"]:
                continue
            a = d["code"]
            danger = d.get("proactive", [])
            observed = d.get("approaching", [])
            prior = d["nav"]
            recent.append((a, d.get("defense"), s["motionClip"], int(s["evasion"])))
            targets = [
                z
                for z in entities(s)
                if z["hp"] >= 1 and abs(z["dx"]) < 3.75 and abs(z["dy"]) < 2.8
            ]
            h = min([r["eta"] for r in danger + observed] or [100])
            protected = s["motionClip"] == "Dash" and s["evasion"]
            current = dict(
                n=n,
                i=i,
                t=t,
                room=s["room"],
                zone=zones.get(s["room"]),
                chapter=s["chapter"],
                pressed=a,
                phase=s["motionClip"],
                heading=s["facing"],
                floor=int(s["grounded"]),
                code=d.get("defense"),
                age=t - previous,
                nav=prior,
                close=len(targets),
                remaining=round(s["dashCd"] * 42),
                ready=int(s["dashReady"]),
                protected=int(protected),
                impact=int(bool(d.get("impact"))),
                pressure=len(danger + observed),
                nearest=h,
                inside=sum(u["eta"] <= 4 for u in danger + observed),
                attacking=sum("Attack" in u["clip"] or "Tackle" in u["clip"] for u in targets),
                cancel=int(protected and (9 <= a <= 17)),
                loss=0,
                absorbed=0,
                evades=0,
                contact=None,
                kind="",
                clip="",
                sequence="",
            )
            selected.append(current)
        if e["dash"]:
            previous = t
        if current is None:
            continue
        for h in e["ledger"]["contacts"]:
            if h["damage"] or h["evaded"] or h["absorbed"]:
                if h["damage"] and not current["loss"]:
                    current["contact"] = t - current["t"]
                    observed = next((q for q in entities(s) if q["uid"] == h["uid"]), {})
                    current["kind"] = observed.get("kind", "unbound")
                    current["clip"] = observed.get("clip", "")
                    current["sequence"] = typed(list(recent))
                current["loss"] += h["damage"]
                current["evades"] += h["evaded"]
                current["absorbed"] += h["absorbed"]
    return selected


def bucket(rows):
    total = []
    for typ in ("combat", "mid", "boss"):
        data = [r for r in rows if r["zone"] == typ]
        for label, predicate in [
            ("all", lambda x: True),
            ("break", lambda x: x["cancel"]),
            ("hold", lambda x: x["protected"] and x["pressed"] < 3),
            ("cluster", lambda x: x["attacking"] > 1),
            ("ambush", lambda x: x["nearest"] > 8),
            ("locked", lambda x: x["phase"] == "Skill"),
            ("aerial", lambda x: not x["floor"]),
        ]:
            pool = [r for r in data if predicate(r)]
            total.append(
                dict(
                    zone=typ,
                    case=label,
                    n=len(pool),
                    hurt=sum(q["loss"] > 0 for q in pool),
                    loss=sum(q["loss"] for q in pool),
                    shield=sum(q["absorbed"] for q in pool),
                    evades=sum(q["evades"] for q in pool),
                )
            )
    return total


def run(label, *refs):
    root = LOG / "exposure" / label
    root.mkdir(exist_ok=False, parents=True)
    seal(root / "cases.json", dict(cases=refs, code=sha(Path(__file__))))
    summary = []
    for ref in refs:
        n, i = ref.split("/")
        data = compile(n, int(i))
        tryrows = [q for q in data if q["loss"] or q["evades"] or q["absorbed"] or q["cancel"]]
        csvout(root / (n + "-" + i + ".csv"), tryrows)
        summary.extend([dict(n=n, i=i) | v for v in bucket(data)])
        print(
            ref,
            len(data),
            sum(q["loss"] for q in data),
            sum(q["loss"] for q in data if q["cancel"]),
            flush=True,
        )
    csvout(root / "summary.csv", summary)


if __name__ == "__main__":
    run(*sys.argv[1:])
