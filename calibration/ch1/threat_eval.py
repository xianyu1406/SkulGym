"""Offline temporal calibration. Damage acknowledgements follow the predictions.
The candidate cannot see a future target, seed or layout name.
"""

from basech import *
from inspectch import sample
from journey import view
from approach import projections
from collections import deque


def evaluate(n, i):
    frames = []
    events = []
    lookback = deque()
    names = {}
    for t, s, d, e in sample(n, i, None):
        if e["transition"]:
            names.clear()
            lookback.clear()
            continue
        keys = {v["uid"]: (v["kind"], v["clip"]) for v in entities(s)}
        names.update(keys)
        if t == d["t"] and d["task"] == "fight" and s["grounded"]:
            for row in projections(view(s)):
                move = d["code"]
                q = dict(
                    batch=n,
                    id=i,
                    t=t,
                    **row,
                    contact=None,
                    loss=0,
                    evasion=False,
                    pressed=6 <= move <= 8,
                    cast=12 <= move <= 14,
                    can_dash=s["dashReady"],
                    legacy=bool(
                        d.get("impact")
                        or 0 < (d.get("eta") or 0) <= 10
                        or any(z["eta"] <= 10 for z in d.get("proactive", ()))
                    ),
                    action=d["nav"],
                    reason=d["defense"],
                )
                lookback.append(q)
                frames.append(q)
        while lookback and t - lookback[0]["t"] > 38:
            lookback.popleft()
        for p in e["ledger"]["contacts"]:
            if not (p["damage"] > 0 or p["evaded"] or p["absorbed"]):
                continue
            kind, anim = names.get(p["uid"], ("", ""))
            if not (kind == "CarleonArcher" or kind == "CarleonManAtArms" and anim == "Tackle"):
                continue
            prior = [q for q in lookback if q["uid"] == p["uid"] and not q["contact"]]
            for q in prior:
                q["contact"] = t + 1 - q["t"]
                q["loss"] = p["damage"]
                q["evasion"] = p["evaded"]
            usable = [q for q in prior if 1 <= q["eta"] <= 15 and 2 <= q["contact"] <= 17]
            immediate = [q for q in usable if q["eta"] <= 7 and q["contact"] <= 11]
            events.append(
                dict(
                    batch=n,
                    id=i,
                    t=t + 1,
                    source=p["uid"],
                    kind=kind,
                    anim=anim,
                    loss=p["damage"],
                    evade=p["evaded"],
                    early=bool(usable),
                    at_contact=bool(immediate),
                    legacy_in_detections=any(q["legacy"] for q in usable),
                    legal=any(q["can_dash"] for q in immediate),
                    casting=any(q["cast"] for q in prior),
                    min_error=min((abs(q["contact"] - q["eta"]) for q in usable), default=None),
                )
            )
    return frames, events


def run(tag, names):
    out = LOG / "line" / tag
    out.mkdir(parents=True, exist_ok=True)
    meta = dict(
        names=names,
        files=manifest(
            [BASE / "approach.py", BASE / "threat_eval.py"]
            + [batch(n) / "session.json" for n in names]
        ),
    )
    if not (out / "spec.json").exists():
        seal(out / "spec.json", meta)
    assert meta == read(out / "spec.json")
    summary = []
    for n in names:
        if (out / f"{n}-stats.json").exists():
            summary.extend(read(out / f"{n}-stats.json")["measures"])
            continue
        samples = []
        events = []
        for t in runs(n):
            if t["status"] == "technical":
                continue
            a, b = evaluate(n, t["id"])
            samples.extend(a)
            events.extend(b)
        if samples:
            csvout(out / f"{n}-alerts.csv", samples)
        if events:
            csvout(out / f"{n}-events.csv", events)
        measures = []
        for k, role in (("CarleonArcher", "line"), ("CarleonManAtArms", "charge")):
            x = [v for v in events if v["kind"] == k]
            y = [v for v in samples if v["role"] == role and 0 <= v["eta"] <= 7]
            z = [v for v in y if v["contact"] and v["contact"] <= 11]
            row = dict(
                batch=n,
                kind=k,
                count=len(x),
                early=sum(v["early"] for v in x),
                loss=sum(v["loss"] for v in x),
                detected_loss=sum(v["loss"] for v in x if v["early"]),
                immediate=sum(v["at_contact"] for v in x),
                dash_ready=sum(v["legal"] for v in x),
                warnings=len(y),
                near_match=len(z),
                within_three=sum(abs(v["contact"] - v["eta"]) <= 3 for v in z),
            )
            measures.append(row)
            print(row, flush=True)
        seal(out / f"{n}-stats.json", dict(measures=measures))
        summary.extend(measures)
    csvout(out / "summary.csv", summary)


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:])
