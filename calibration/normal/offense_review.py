"""Per-motion debit, cancellation and distance at requests. No replay to the game."""

from basech import *
from arena_lab import read_zone
from collections import defaultdict, Counter
from statistics import median


def analyze(k, folder):
    n, i, room = k.split("/")
    row = runs(n, False)[int(i)]
    f = batch(n) / row["file"]
    assert row["status"] not in ("active", "technical") and row["sha256"] == sha(f)
    zone = next(z for z in row["regions"] if z["room"] == int(room))
    moves = {}
    choices = Counter()
    deadline = None
    harms = Counter()
    next_key = None
    prior_action = {}
    for step, s, d, e in read_zone(f, zone):
        t = step - 1
        goal = next((u for u in entities(s) if u["uid"] == d.get("slot")), None)
        if t == d["t"] and d["task"] in ("fight", "boss") and goal and not s["blocked"]:
            choices["active"] += 1
            if s["skill1Ready"] and not s["hasLooseHead"] and not goal["immune"] and s["grounded"]:
                dist = goal["dx"]
                if abs(goal["dy"]) < 0.69 and dist * s["facing"] >= -0.21 and abs(dist) < 6.1:
                    choices["aligned"] += 1
                    if 12 <= d["code"] <= 14:
                        choices["throw"] += 1
                    elif abs(dist) <= 0.48:
                        choices["close"] += 1
                    else:
                        choices[d["nav"]] += 1
        post = e["state"]
        for entry in post["events"]:
            if (
                entry["src"] != s["playerId"]
                or entry["kind"] != "start"
                or entry["key"] != "Motion"
            ):
                continue
            action = entry["clip"]
            uid = entry["move"]
            if next_key in moves:
                m = moves[next_key]
                m["until"] = step - m["t"]
                m["following"] = action
                m["age"] = s["motionTime"] if s["motionClip"] == m["clip"] else None
            phase = s["motionTime"]
            moves[uid] = dict(
                t=step,
                uid=uid,
                clip=action,
                prior=s["motionClip"],
                phase=phase,
                nav=d["nav"],
                code=d["code"],
                target=d.get("slot"),
                range=round(goal["dx"] * s["facing"], 3) if goal else None,
                dy=round(goal["dy"], 3) if goal else None,
                immune=goal["immune"] if goal else None,
                until=None,
                following="",
                age=None,
                primary=0.0,
                damage=0.0,
                skill=0.0,
                bonus=0.0,
                direct=0.0,
                basic=0.0,
                first=None,
                impact=None,
            )
            next_key = uid
        for hit in e.get("outgoing", ()):
            if hit["origin"] == "unassigned":
                continue
            actual = hit["debit"]
            harms[hit["tag"]] += actual
            m = moves.get(hit["move"])
            if m is None:
                continue
            m["damage"] += actual
            m["primary"] += actual * (hit["actor"] == m["target"])
            m["skill"] += actual * (hit["tag"] == "Skill")
            m["basic"] += actual * (hit["tag"] == "Basic")
            m["bonus"] += actual * (hit["tag"] == "Item")
            if hit["tag"] in ("Basic", "Skill"):
                m["direct"] += actual
                if m["first"] is None:
                    m["first"] = step - m["t"] + 1
                    m["impact"] = s["motionTime"]
    rows = list(moves.values())
    dest = folder / k.replace("/", "-")
    if rows:
        csvout(dest.with_suffix(".csv"), rows)
    stats = {}
    for name in ("AttackA", "AttackB", "JumpAttack", "Skill"):
        group = [q for q in rows if q["clip"] == name]
        if not group:
            continue
        delay = [q["until"] for q in group if q["until"]]
        pts = [q["first"] for q in group if q["first"]]
        stats[name] = dict(
            n=len(group),
            duration=median(delay) if delay else 0,
            impact=median(pts) if pts else None,
            land=sum(q["direct"] > 0 for q in group),
            primary=sum(q["primary"] for q in group),
            direct=sum(q["direct"] for q in group),
            total=sum(q["damage"] for q in group),
            miss=Counter(q["following"] for q in group if not q["direct"]),
        )
    seal(
        dest.with_suffix(".json"),
        dict(
            file=row["sha256"],
            begin=zone["start"],
            length=zone["end"] - zone["start"],
            stats=stats,
            periods=choices,
            actual=harms,
        ),
    )
    print(
        k,
        [(kind, z["n"], z["land"], round(z["total"]), z["duration"]) for kind, z in stats.items()],
        choices.most_common(5),
        flush=True,
    )


if __name__ == "__main__":
    p = LOG / "offense" / sys.argv[1]
    p.mkdir(exist_ok=False, parents=True)
    seal(p / "source.json", manifest([Path(__file__), BASE / "arena_lab.py"]))
    for arg in sys.argv[2:]:
        analyze(arg, p)
