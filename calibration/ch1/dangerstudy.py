"""Retrospective phase fitting from development receipts only. No hidden clocks.
Proximity associations remain hypotheses and never rewrite the damage ledger.
"""

from basech import *
from inspectch import sample
from statistics import median


def retrospective(label, index):
    identities = set()
    previous = {}
    timeline = []
    for t, s, d, f in sample(label, index, None):
        if f["transition"]:
            break
        assert s["map"][:2] in DEV
        identities.update(s["enemyIds"])
        yield t, s, d, f, identities


def extract(label, index):
    poses = {}
    steps = defaultdict(list)
    timeline = []
    rate = Counter()
    examples = []
    contacts = []
    actual = []
    for t, s, d, f, identities in retrospective(label, index):
        entities_now = entities(s)
        actors = {a["uid"]: a for a in entities_now}
        if t == d["t"]:
            timeline.append((t, bool(s["dashReady"]), s["motionClip"], int(d["code"])))
            for q in actors.values():
                if not q["clip"]:
                    continue
                examples.append(
                    dict(
                        t=t,
                        uid=q["uid"],
                        kind=q["kind"],
                        animation=q["clip"],
                        relative=q["dx"],
                        vertical=q["dy"],
                        face=q["face"],
                        step=q["age"],
                    )
                )
        for u, e in actors.items():
            k = (e["kind"], e["clip"])
            a = poses.get(u)
            if e["clip"] and a and e["clip"] == a["clip"] and 0.003 < e["age"] - a["age"] < 0.1:
                steps[k].append(round(1 / (e["age"] - a["age"]), 4))
        for x in f["ledger"]["contacts"]:
            if not x["damage"] and not x["evaded"]:
                continue
            u = x["uid"]
            ref = actors.get(u)
            relation = "bound" if ref is not None else "unknown"
            if u not in identities:
                nearby = [
                    q
                    for q in actors.values()
                    if abs(x["event_x"] - q["x"]) < 0.38
                    and -0.16 < x["event_y"] - q["y"] < 1.55
                    and q["clip"]
                    and q["age"] > 0
                ]
                if len(nearby) == 1:
                    ref = nearby[0]
                    relation = "spatial_only"
            last = [q for q in timeline[-5:] if 4 <= t - q[0] <= 12 and q[1]]
            contacts.append(
                dict(
                    t=t,
                    source=u,
                    channel=x["channel"],
                    relationship=relation,
                    uid=ref["uid"] if ref else None,
                    kind=ref["kind"] if ref else "",
                    animation=ref["clip"] if ref else "",
                    progress=ref["age"] if ref else None,
                    dx=ref["dx"] if ref else None,
                    dy=ref["dy"] if ref else None,
                    facing=ref["face"] if ref else None,
                    damage=x["damage"],
                    avoided=x["evaded"],
                    available=bool(last),
                    request=any(6 <= a[3] <= 8 for a in last),
                    previous_clip=last[-1][2] if last else None,
                )
            )
        if f["dash"]:
            actual.append(t)
        poses = actors
    rows = []
    for z in contacts:
        z["real_start"] = any(1 <= z["t"] - j < 14 for j in actual)
    by = defaultdict(list)
    for q in examples:
        by[q["uid"]].append(q)
    for c in contacts:
        if c["uid"] is None:
            continue
        lead = [
            q
            for q in by[c["uid"]]
            if 1 <= c["t"] - q["t"] <= 12 and q["animation"] == c["animation"]
        ]
        c["visible_before"] = max([c["t"] - v["t"] for v in lead], default=None)
    return steps, contacts, examples


def group_pulses(arr):
    clusters = []
    for row in sorted(arr, key=lambda x: x["at"]):
        if not clusters or row["at"] - clusters[-1][0]["at"] > 6:
            clusters.append([])
        clusters[-1].append(row)
    return clusters


def estimate(estimates, receipts):
    phases = []
    groups = defaultdict(list)
    for q in receipts:
        key = (q["kind"], q["animation"])
        if key not in estimates or not q["animation"] or q["channel"] == "Projectile":
            continue
        if len(estimates[key]) < 22:
            continue
        period = round(median(estimates[key]))
        if period > 210:
            continue
        groups[key].append(q | dict(period=period, at=round(q["progress"] * period)))
    for (kind, clip), rows in groups.items():
        for cluster in group_pulses(rows):
            if len(cluster) < 3:
                continue
            phases.append(
                dict(
                    kind=kind,
                    clip=clip,
                    period=rows[0]["period"],
                    percent=round(median(v["progress"] for v in cluster), 5),
                    t0=min(q["at"] for q in cluster),
                    t1=max(q["at"] for q in cluster),
                    n=len(cluster),
                    spatial=sum(v["relationship"] == "spatial_only" for v in cluster),
                    loss=sum(q["damage"] for q in cluster),
                    evaded=sum(q["avoided"] for q in cluster),
                    ready=sum(q["available"] for q in cluster),
                    attempted=sum(q["request"] for q in cluster),
                    early=sum((q["visible_before"] or 0) >= 5 for q in cluster),
                    dx=round(float(np.quantile([abs(q["dx"]) for q in cluster], 0.95)), 3),
                    dy=round(float(np.quantile([abs(q["dy"]) for q in cluster], 0.95)), 3),
                )
            )
    return sorted(phases, key=lambda item: -item["loss"])


def study():
    path = LOG / "threats" / "pass01"
    path.mkdir(parents=True, exist_ok=False)
    groups = ["probe01", "probe02", "park01", "park02", "cast01", "dev01"]
    all_contacts = []
    fit = []
    estimates = defaultdict(list)
    test = []
    for n in groups:
        for t in runs(n):
            assert t["map"][:2] in DEV and t["status"] not in ("technical", "map_mismatch")
            s, events, history = extract(n, t["id"])
            ev = [q | dict(phase=n, id=t["id"], room=t["map"]) for q in events]
            if n == "dev01":
                test.append((n, t["id"], ev, history))
            else:
                fit.extend(ev)
                for k, v in s.items():
                    estimates[k].extend(v)
            all_contacts.extend(ev)
        print("offline", n, len(all_contacts), flush=True)
    phases = estimate(estimates, fit)
    csvout(path / "phases.csv", phases)
    csvout(path / "retrospective.csv", all_contacts)
    seal(
        path / "protocol.json",
        dict(
            fit=groups[:-1],
            test=groups[-1],
            files={q: sha(batch(q) / "session.json") for q in groups},
            cause="Position alone is not source attribution. Diagnostic only. Test is an earlier policy-selection set, independent only with respect to the fit.",
            code=sha(Path(__file__)),
        ),
    )
    out = []
    for n, i, ev, hist in test:
        for ph in phases:
            p = ph["period"]
            risk = [
                (a["t"], a["uid"])
                for a in hist
                if a["kind"] == ph["kind"]
                and a["animation"] == ph["clip"]
                and 1 <= ph["t0"] - round(p * a["step"]) <= 9
                and abs(a["relative"]) <= ph["dx"] + 0.5
                and abs(a["vertical"]) <= ph["dy"] + 0.55
            ]
            occasions = [
                q
                for q in ev
                if ph["kind"] == q["kind"]
                and ph["clip"] == q["animation"]
                and ph["t0"] - 2 <= round(p * q["progress"]) <= ph["t1"] + 2
            ]
            warnings = [
                v
                for v in risk
                if any(q["uid"] == v[1] and 0 < q["t"] - v[0] <= 13 for q in occasions)
            ]
            ontime = [
                q for q in occasions if any(q["uid"] == u and 0 < q["t"] - t <= 13 for t, u in risk)
            ]
            out.append(
                dict(
                    phase=n,
                    id=i,
                    kind=ph["kind"],
                    clip=ph["clip"],
                    t0=ph["t0"],
                    n=len(occasions),
                    alerts=len(risk),
                    relevant=len(warnings),
                    covered=len(ontime),
                    ready=sum(v["available"] for v in ontime),
                    started=sum(v["real_start"] for v in ontime),
                    hp=sum(v["damage"] for v in ontime),
                )
            )
    csvout(path / "coverage.csv", out)
    for r in phases[:10]:
        print(r)


if __name__ == "__main__":
    study()
