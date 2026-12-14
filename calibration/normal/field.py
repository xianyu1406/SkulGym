"""Offline behavior diagnostics. Keep motion/visibility at contact and each attempt around it."""

from basech import *
from inspectch import sample
from collections import deque
from outledger import adjusted


def active(n, i):
    v = runs(n, False)[i]
    assert v.get("sha256") and sha(batch(n) / v["file"]) == v["sha256"]
    return v


def inspect(n, i):
    v = active(n, i)
    summary = []
    contacts = []
    motions = []
    ups = []
    prices = []
    states = {}
    recent = deque(maxlen=12)
    previous = None
    counts = Counter()
    last_dash = -400
    for t, s, d, e in sample(n, i, None):
        if s["room"] != previous:
            states.clear()
            recent.clear()
            previous = s["room"]
            last_dash = -400
            counts.clear()
        if not s["playerId"]:
            continue
        stamp = dict(batch=n, id=i, t=t + 1, chapter=s["chapter"], room=s["room"], scene=s["map"])
        if t == d["t"]:
            recent.append(
                (t, d["code"], d["nav"], d.get("defense"), s["motionClip"], int(s["dashReady"]))
            )
            if d["code"] == 98:
                prices.append(
                    stamp
                    | dict(
                        task=d["task"],
                        intent=(d.get("object") or {}).get("name", ""),
                        offers="|".join(o["name"] for o in obj(s) if o["popup"]),
                        items="|".join(s["items"]),
                        gold=s["gold"],
                        hp=s["hp"],
                    )
                )
        for a in entities(s):
            k = a["uid"]
            prev = states.get(k)
            age = a["age"] or 0
            if not prev or a["clip"] != prev["clip"] or age < prev["age"] - 0.25:
                motions.append(
                    stamp
                    | dict(
                        uid=k,
                        name=a["kind"],
                        maxhp=a["maxhp"],
                        clip=a["clip"],
                        life=a["hp"],
                        dx=round(a["dx"], 2),
                        dy=round(a["dy"], 2),
                        facing=a["face"],
                        age=age,
                        immune=a["immune"],
                    )
                )
                a["animation_start"] = t
            else:
                a["animation_start"] = prev["animation_start"]
            a["age"] = age
            a["last"] = t
            states[k] = a
        for h in e["ledger"]["contacts"]:
            if h["evaded"] or h["absorbed"] or h["damage"]:
                k = h["uid"]
                a = states.get(k, {})
                contacts.append(
                    stamp
                    | dict(
                        uid=k,
                        source=a.get("kind", "unbound"),
                        channel=h["channel"],
                        shot=h["shot"],
                        amount=h["damage"],
                        shield=h["absorbed"],
                        evade=h["evaded"],
                        prior=counts[k],
                        move=h["move"],
                        clip=a.get("clip"),
                        elapsed=t - a.get("animation_start", t),
                        age=a.get("age"),
                        seen_ago=t - a.get("last", t),
                        dx=a.get("dx"),
                        dy=a.get("dy"),
                        face=a.get("face"),
                        pose=s["motionClip"],
                        x=s["footX"],
                        y=s["footY"],
                        vx=s["vx"],
                        vy=s["vy"],
                        ground=s["grounded"],
                        ready=s["dashReady"],
                        evasion=s["evasion"],
                        dash_ago=t - last_dash,
                        blocked=s["blocked"],
                        lossbefore=s["hp"],
                        guard=d.get("defense"),
                        nav=d["nav"],
                        recent=typed(recent.copy() and list(recent) or []),
                        event_x=h["event_x"],
                        event_y=h["event_y"],
                    )
                )
                counts[k] += h["damage"] > 0
        if e["dash"]:
            last_dash = t
        if e["heal"] or s["items"] != e["state"]["items"]:
            u = e["state"]
            ups.append(
                stamp
                | dict(
                    hp=s["hp"],
                    after=u["hp"],
                    cap=u["maxHp"],
                    heal=e["heal"],
                    gold=u["gold"] - s["gold"],
                    items="|".join(u["items"]),
                    key=e["key"],
                    block=u["blocked"],
                )
            )
    return dict(contacts=contacts, motions=motions, health=ups, actions=prices)


def summarize(files):
    counter = Counter()
    for row in files["contacts"]:
        if row["amount"]:
            counter[(row["chapter"], row["source"], row["clip"])] += row["amount"]
    return [(k, round(v, 2)) for k, v in counter.most_common(7)]


def collect(n, ids):
    for i in ids:
        folder = LOG / "field" / n / str(int(i))
        if (folder / "receipt.json").exists():
            continue
        v = active(n, int(i))
        if v["status"] == "technical":
            continue
        data = inspect(n, int(i))
        folder.mkdir(exist_ok=True, parents=True)
        for k, r in data.items():
            if r:
                csvout(folder / (k + ".csv"), r)
        report = summarize(data)
        seal(
            folder / "receipt.json",
            dict(raw=v["sha256"], source=sha(Path(__file__)), damage=report),
        )
        print(n, i, report, flush=True)


if __name__ == "__main__":
    collect(sys.argv[1], sys.argv[2:] or range(len(runs(sys.argv[1]))))
