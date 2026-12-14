from common53 import *
from flight53 import load_phase


def fit(dest):
    samples = []
    for t, raw in load_phase(V52, "exam"):
        if t["status"] == "invalid":
            continue
        states = [q["state"] for q in raw if "state" in q]
        for i, id in enumerate(t["ids"]):
            hit = -1000
            for j, s in enumerate(states):
                if id not in s["enemyIds"]:
                    break
                if any(
                    e["dst"] == id
                    and e["kind"] == "health"
                    and e["src"] == s["playerId"]
                    and e["amount"] > 0
                    for e in s["events"]
                ):
                    last = hit
                    hit = j
                    u = loc(states[j - 1], id)
                    interrupted = u[3] == "Attack"
                    phase = int(round(u[4] * 105)) if interrupted else -1
                elif j == hit + 18:
                    x, y, f, c, _ = loc(s, id)
                    direction = (s["footX"] - x) * f > 0
                    dist = round(abs(s["footX"] - x) * 1000)
                    v = 0
                    for k in range(j + 1, min(j + 41, len(states))):
                        next_s = states[k]
                        if id not in next_s["enemyIds"]:
                            break
                        xx, _, ff, cc, _ = loc(next_s, id)
                        if cc.startswith("Hit"):
                            break
                        if cc == "Attack" or abs(x - xx) > 0.015:
                            v = k - j
                            break
                    if v or k - j >= 5:
                        samples.append(
                            dict(
                                seed=t["seed"],
                                idx=i,
                                prior_hit=hit - last,
                                phase=phase,
                                interrupt=int(interrupted),
                                toward=int(direction),
                                dist=dist,
                                delay=v,
                                lag=k - j,
                            )
                        )
    csvout(dest / "recovery-fit.csv", samples)
    for z in (17, 694):
        for r in (0, 1):
            for p in ("normal", "rapid", "interrupt"):
                q = [
                    t
                    for t in samples
                    if t["seed"] == z
                    and ((t["dist"] <= 1600) == bool(r))
                    and (
                        "interrupt"
                        if t["interrupt"]
                        else "rapid"
                        if t["prior_hit"] <= 24
                        else "normal"
                    )
                    == p
                ]
                print(
                    z,
                    r,
                    p,
                    len(q),
                    sum(0 < t["delay"] <= 3 for t in q),
                    Counter(t["delay"] for t in q).most_common(6),
                )


if __name__ == "__main__":
    fit(OUT)
