"""Per-instance pressure and healing during elite fights. Offline only.
UIDs are unique only within the same recorded arena. No assumption that a
large HP increase came from a given ability solely because its name matched.
"""

from basech import *
from collections import Counter, defaultdict


def read_zone(f, z):
    t = 0
    d = None
    prev = None
    with gzip.open(f, "rb") as fp:
        for l in fp:
            if l.startswith(b'{"kind":"decision"'):
                if t >= z["start"]:
                    d = json.loads(l)
                continue
            if not l.startswith(b'{"kind":"frame"'):
                continue
            t += 1
            if t < z["start"]:
                continue
            if t > z["end"]:
                break
            e = json.loads(l)
            if prev and d:
                yield t, prev, d, e
            prev = e["state"]


def item(a, t):
    return dict(
        uid=a["uid"],
        start=t,
        end=t,
        type=a["kind"],
        maximum=a["maxhp"],
        minimum=a["hp"],
        initial=a["hp"],
        final=a["hp"],
        scaling=[],
        damage=0.0,
        recovery=0.0,
        assigned=0.0,
        near=0,
        airborne=0,
        choices=0,
        focused=0,
        switches=0,
        native_losses=0.0,
        cuts=Counter(),
        debits=Counter(),
        inflow=Counter(),
        shapes=Counter(),
        action=Counter(),
        first_damage=None,
        killed=None,
    )


def read_trial(name, i, folder):
    v = runs(name, False)[i]
    assert v["status"] not in ("technical", "active")
    f = batch(name) / v["file"]
    assert sha(f) == v["sha256"]
    for z in v["regions"]:
        if z.get("kind") != "mid":
            continue
        facts = {}
        before = {}
        hpplus = []
        frames = []
        log = []
        last = None
        ticks = Counter()
        for t, s, d, e in read_zone(f, z):
            foe = entities(s)
            post = e["state"]
            post_foes = entities(post)
            now = {q["uid"]: q for q in foe if q["maxhp"] >= 350 and q["maxhp"] != 3000}
            for uid, a in now.items():
                if uid not in facts:
                    facts[uid] = item(a, t - 1)
                r = facts[uid]
                r["end"] = t
                old = before.get(uid, a)
                if (
                    a["clip"] != old["clip"]
                    or a["age"] is not None
                    and old["age"] is not None
                    and old["age"] - a["age"] > 0.42
                ):
                    log.append(
                        dict(
                            t=t - 1,
                            uid=uid,
                            enter=a["clip"],
                            leave=old["clip"],
                            hp=a["hp"],
                            dx=a["dx"],
                            dy=a["dy"],
                        )
                    )
                b = next((q for q in post_foes if q["uid"] == uid), None)
                value = b["hp"] if b else 0 if uid in e.get("deaths", []) else a["hp"]
                if (
                    b
                    and b["maxhp"] != a["maxhp"]
                    and value == b["maxhp"]
                    and a["hp"] == a["maxhp"]
                    and r["damage"] == 0
                ):
                    r["scaling"].append(dict(at=t, before=a["maxhp"], after=b["maxhp"]))
                    r.update(initial=value, maximum=value, final=value, minimum=value)
                    continue
                r["minimum"] = min(value, r["minimum"])
                r["final"] = value
                net = value - a["hp"]
                r["damage"] += max(0, -net)
                r["recovery"] += max(0, net)
                if value < 0.001:
                    r["killed"] = t
                r["action"][a["clip"]] += 1
                if net > 0:
                    r["inflow"][a["clip"]] += net
                    hpplus.append(
                        dict(
                            t=t,
                            uid=uid,
                            hp_pre=a["hp"],
                            hp_post=value,
                            increase=net,
                            own=a["clip"],
                            simultaneous=[
                                (k, q["clip"], q["age"]) for k, q in now.items() if q["clip"]
                            ],
                            distance=a["dx"],
                        )
                    )
                r["near"] += int(abs(a["dx"]) < 1.66 and abs(a["dy"]) < 1.38)
                r["airborne"] += int(s["grounded"] and a["dy"] > 1.62)
                if d["t"] == t - 1 and d.get("slot") == uid:
                    r["choices"] += 1
                    r["switches"] += int(last is not None and last != uid)
                    r["cuts"][d["nav"]] += 1
                    last = uid
                if d.get("slot") == uid:
                    r["focused"] += 1
            if "outgoing" not in e and e.get("dealt", 0):
                raise ValueError("unaccounted hits")
            for h in e.get("outgoing", ()):
                if h["actor"] not in facts or h["origin"] == "unassigned":
                    continue
                r = facts[h["actor"]]
                r["debits"][h["tag"]] += h["debit"]
                r["assigned"] += h["debit"]
                if r["first_damage"] is None:
                    r["first_damage"] = t
            for h in e["ledger"]["contacts"]:
                if h["uid"] not in facts:
                    continue
                r = facts[h["uid"]]
                spell = next(
                    (j["name"].split("(")[0] for j in s["orbs"] if j["id"] == h["shot"]), None
                )
                r["native_losses"] += h["damage"]
                r["shapes"][spell or now.get(h["uid"], {}).get("clip") or h["channel"]] += h[
                    "damage"
                ]
            if e.get("player_cast"):
                ticks[s["motionClip"] or post["motionClip"]] += 1
            if d["t"] == t - 1:
                frames.append(
                    dict(
                        t=t - 1,
                        target=d.get("slot"),
                        nav=d["nav"],
                        decision=d["code"],
                        intent=d.get("base"),
                        guard=d.get("defense"),
                        hp=s["hp"],
                        head=s["hasLooseHead"],
                        primary=s["skill1Ready"],
                        secondary=s["skill2Ready"],
                        facing=s["facing"],
                        x=s["footX"],
                        y=s["footY"],
                        state=s["motionClip"],
                        actors=[
                            (uid, q["hp"], q["dx"], q["dy"], q["clip"], q["immune"])
                            for uid, q in now.items()
                        ],
                    )
                )
            before = now
        if not facts:
            continue
        path = folder / (name + "-" + str(i) + "-" + str(z["room"]))
        path.mkdir(exist_ok=False)
        seal(path / "events.json", dict(health=hpplus, actions=log))
        with gzip.open(path / "decisions.jsonl.gz", "xt", encoding="utf8") as g:
            for q in frames:
                g.write(typed(q) + "\n")
        summary = dict(
            n=name,
            i=i,
            room=z["room"],
            chapter=z["chapter"],
            dealt=z["output"],
            lost=z["loss"],
            time=z["duration"],
            first=z["start"],
            analysis=sha(Path(__file__)),
            inflows=sum(h["recovery"] for h in facts.values()),
            target_losses=sum(h["damage"] for h in facts.values()),
            actors=list(facts.values()),
            casts=ticks,
            raw=v["sha256"],
        )
        seal(path / "actors.json", summary)
        print(
            z["chapter"],
            z["room"],
            z["duration"],
            z["output"],
            z["loss"],
            "healed",
            round(summary["inflows"], 2),
        )
        for uid, r in facts.items():
            print(
                uid,
                round(r["maximum"]),
                round(r["minimum"]),
                round(r["final"]),
                round(r["assigned"]),
                round(r["recovery"]),
                r["switches"],
                r["cuts"].most_common(3),
            )


if __name__ == "__main__":
    dest = LOG / "encounters" / sys.argv[1]
    dest.mkdir(parents=True, exist_ok=False)
    for spec in sys.argv[2:]:
        n, i = spec.split("/")
        read_trial(n, int(i), dest)
