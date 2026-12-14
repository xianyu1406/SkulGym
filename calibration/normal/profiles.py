"""Fit attack phase landmarks from real, attributable contacts.
Keep event counts, actor counts and spread. No world, scene or trial keys in inference."""

from basech import *
from inspectch import sample
from statistics import median


def trace(n, i):
    game = runs(n, False)[i]
    assert game.get("sha256") == sha(batch(n) / game["file"])
    old = {}
    timing = defaultdict(list)
    events = []
    for t, s, d, e in sample(n, i, None):
        if e["transition"]:
            old.clear()
            continue
        seen = {a["uid"]: a for a in entities(s)}
        for k, q in seen.items():
            p = old.get(k)
            if (
                q["clip"]
                and p
                and q["clip"] == p["clip"]
                and p["age"] is not None
                and q["age"] is not None
            ):
                a = q["age"] - p["age"]
                if 0.0018 < a < 0.085:
                    timing[(q["kind"], q["clip"])].append(1 / a)
        for h in e["ledger"]["contacts"]:
            q = seen.get(h["uid"])
            if (
                not q
                or not q["clip"]
                or not q["age"]
                or not (h["damage"] or h["evaded"] or h["absorbed"])
            ):
                continue
            events.append(
                dict(
                    n=n,
                    i=i,
                    t=t,
                    uid=h["uid"],
                    move=h["move"],
                    shot=h["shot"],
                    name=q["kind"],
                    clip=q["clip"],
                    age=q["age"],
                    dx=q["dx"],
                    dy=q["dy"],
                    face=q["face"],
                    channel=h["channel"],
                    damage=h["damage"],
                    avoided=int(h["evaded"]),
                )
            )
        old = seen
    return events, timing


def learn(events, table, minimum):
    groups = defaultdict(list)
    for e in events:
        groups[(e["name"], e["clip"])].append(e)
    result = {}
    for (name, clip), r in groups.items():
        if name in ("Unspecified", "Yggdrasil") or len(table[name, clip]) < 10:
            continue
        if len({(a["n"], a["i"], a["uid"], a["move"]) for a in r}) < minimum:
            continue
        if not any(
            c in clip.lower()
            for c in (
                "attack",
                "tackle",
                "swing",
                "cast",
                "spin",
                "thrust",
                "rush",
                "stomp",
                "slash",
                "hitdown",
                "slam",
            )
        ):
            continue
        r = [
            q for q in r if abs(q["dx"]) < 8 and abs(q["dy"]) < 3.5 and q["channel"] != "Projectile"
        ]
        if len(r) < minimum:
            continue
        period = round(median(table[name, clip]))
        if not 15 < period < 450:
            continue
        # Separate truly distinct bursts. Broad or irregular progress is
        # a warning interval rather than a claim of unavoidable contact.
        split = []
        for age, h in sorted([(round(period * x["age"]), x) for x in r], key=lambda v: v[0]):
            if not split or age > split[-1][-1][0] + 14:
                split.append([])
            split[-1].append((age, h))
        prior = []
        for sample0 in split:
            if len(sample0) < minimum:
                continue
            first = sample0[0][0]
            last = sample0[-1][0]
            if last - first > 28:
                last = first + 21
            locs = [x[1] for x in sample0]
            radius = min(5.8, 0.47 + max(abs(row["dx"]) for row in locs))
            height = min(2.25, 0.85 + max(abs(row["dy"]) for row in locs))
            both = any(a["dx"] * a["face"] > 0.57 for a in locs)
            cost = median([a["damage"] for a in locs if a["damage"] > 0] or [5])
            prior.append(
                dict(
                    rate=period,
                    first=first,
                    last=last,
                    n=len(locs),
                    radius=round(radius, 3),
                    height=round(height, 3),
                    cost=cost,
                    positional=both,
                )
            )
        if prior:
            result[name + "/" + clip] = prior
    return result


def fit(tag, points):
    out = LOG / "timings" / tag
    out.mkdir(exist_ok=False, parents=True)
    seal(out / "roster.json", dict(points=points, source=sha(Path(__file__)), role="fit"))
    combined = defaultdict(list)
    events = []
    for key in points:
        n, i = key.split("/")
        rows, samples = trace(n, int(i))
        for k, v in samples.items():
            combined[k].extend(v)
        events.extend(rows)
    result = learn(events, combined, 2)
    if events:
        csvout(out / "contacts.csv", events)
    csvout(
        out / "clocks.csv",
        [
            dict(name=a, clip=b, ticks=len(v), duration=median(v))
            for (a, b), v in sorted(combined.items())
            if len(v) > 3
        ],
    )
    seal(out / "learned.json", result)
    print(len(events), len(result), sorted(result))


if __name__ == "__main__":
    fit(sys.argv[1], sys.argv[2:])
