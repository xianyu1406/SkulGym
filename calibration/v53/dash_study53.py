"""Exploratory diagnostic, strictly post-freeze. Score a proposed dash before applying the key."""

from common53 import *

CURVE = tuple(np.cumsum(read(ROOT / "configs/v3/ent.json")["dash_curve"]) * 1e-6)


def forecast(dx, dy, vx, vy, w, h, face, lag=1):
    for j in range(1, 13):
        travel = 0 if j <= lag else CURVE[j - lag - 1]
        if abs(dx + j * vx - face * travel) <= w + 0.30 and -0.30 <= dy + j * vy <= h + 0.30:
            return j
    return 0


def run(src, dest):
    # A separate, descriptive sensitivity calculation. No change to official alerts.
    rows = []
    trials = {
        (int(r["id"]), int(r["src"]), int(r["shot"])): r
        for r in csvread(src / "shots.csv")
        if r["phase"] == "exam"
    }
    for record in stream(src / "live.jsonl.gz"):
        if record["phase"] != "exam" or record["seed"] != 17:
            continue
        frames = [record["start"], *record["frames"]]
        for choice in record["decisions"]:
            t = choice["t"]
            f = frames[t]
            a = f["arc"]
            proposed = 6 <= choice["original"] <= 8
            observed = {
                (u, i): (static, trend) for u, i, born, static, trend, l, r in choice["watch"]
            }
            for u, i, px, py, vx, vy in a["positions"]:
                first, second = observed[u, i]
                hit = trials[record["id"], u, i]
                args = (px - a["foot"], py, vx, vy, a["width"], a["height"])
                paths = [forecast(*args, d) for d in (f["face"], -f["face"])]
                contact = int(hit["contact"]) if hit["contact"] else None
                if contact and contact <= t:
                    continue
                rows.append(
                    dict(
                        id=record["id"],
                        src=u,
                        shot=i,
                        arm=record["arm"],
                        name=record["name"],
                        tick=t,
                        lead=contact - t if contact else None,
                        damage=float(hit["loss"]),
                        static=int(0 < first <= 12),
                        trend=int(0 < second <= 12),
                        either=int(0 < first <= 12 or 0 < second <= 12),
                        proposed=proposed,
                        face=f["face"],
                        dx=round(px - a["foot"], 3),
                        dy=round(py, 3),
                        planned=paths[0] if proposed else 0,
                        opposite=paths[1] if proposed else 0,
                        actual=choice["code"],
                        base=choice["original"],
                    )
                )
    summary = []
    for channel in ("static", "trend", "either", "with_dash", "uncertain_heading"):
        flagged = covered = timely = window = 0
        for key, g in group(rows, "id", "src", "shot"):

            def active(q):
                if channel == "with_dash":
                    return q["either"] or q["planned"]
                if channel == "uncertain_heading":
                    return q["either"] or q["planned"] or q["opposite"]
                return q[channel]

            cues = [q for q in g if active(q)]
            flagged += bool(cues)
            window += len(cues)
            covered += any(q["damage"] and 1 <= q["lead"] <= 12 for q in cues)
            timely += any(q["damage"] and 4 <= q["lead"] <= 12 for q in cues)
        summary.append(
            dict(
                feature=channel, shots=flagged, windows=window, lead_1_12=covered, lead_4_12=timely
            )
        )
    csvout(dest / "forecast-extension.csv", summary)
    csvout(
        dest / "dash-risk.csv",
        [q for q in rows if q["proposed"] or q["damage"] and q["lead"] <= 12],
    )
    print(summary)


if __name__ == "__main__":
    run(OUT / "results", OUT)
