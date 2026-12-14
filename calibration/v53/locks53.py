"""Estimate re-entry transitions from development episodes without using any exam outcome."""

from common53 import *
from flight53 import load_phase


def run(dest):
    stats = []
    for t, data in load_phase(V52, "exam"):
        if t["status"] == "invalid":
            continue
        history = {}
        for tick, r in enumerate(row for row in data if "state" in row):
            s = r["state"]
            for j, u in enumerate(t["ids"]):
                if u not in s["enemyIds"]:
                    continue
                x, y, d, c, v = loc(s, u)
                wind = c == "Attack" and 0 < round(v * 105) <= 45
                hit = c.startswith("Hit")
                q = history.setdefault(
                    u,
                    dict(
                        last_attack=-1000, last_hit=-1000, age=0, wind=False, hit=False, face=d, c=c
                    ),
                )
                previous = q["last_attack"]
                elapsed = tick - previous
                if any(
                    e["kind"] == "health"
                    and e["dst"] == u
                    and e["src"] == s["playerId"]
                    and e["amount"] > 0
                    for e in s["events"]
                ):
                    q["last_hit"] = tick
                if q["hit"] and not hit:
                    q["age"] = tick
                if (wind and not q["wind"]) or (
                    not hit and not q["wind"] and tick - q["last_hit"] < 55
                ):
                    stats.append(
                        dict(
                            seed=t["seed"],
                            slot=j,
                            id=t["id"],
                            tick=tick,
                            attack=int(wind),
                            post=tick - q["last_hit"],
                            since=elapsed,
                            dx=round(1000 * (s["footX"] - x)),
                            face=d,
                            prev=q["c"],
                            change=q["face"] != d,
                            actor=c,
                            x=round(x * 1000),
                        )
                    )
                if wind and not q["wind"]:
                    q["last_attack"] = tick
                q.update(wind=wind, hit=hit, c=c, face=d)
    csvout(dest / "reentry.csv", stats)
    for z in (17, 694):
        a = [q for q in stats if q["seed"] == z and q["attack"]]
        print(
            z,
            "prior",
            Counter(q["since"] for q in a if q["since"] < 1000).most_common(12),
            "min gap",
            min(q["since"] for q in a),
        )
        print("since hit", Counter(q["post"] for q in a if q["post"] < 1000).most_common(15))
        b = [
            q
            for q in stats
            if q["seed"] == z and q["post"] >= 19 and q["post"] < 35 and abs(q["dx"]) < 1300
        ]
        print(Counter((q["attack"], q["since"] // 10 if q["since"] < 100 else 10) for q in b))
        print(Counter((q["attack"], q["post"]) for q in b).most_common(25))


if __name__ == "__main__":
    run(OUT)
