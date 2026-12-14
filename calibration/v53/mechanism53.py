"""Side-by-side true trajectories after the registered main experiment. No replay drives the client."""

from common53 import *


def gather(t):
    rows = stream(OUT / "coast" / t["file"])
    ticks = []
    key = None
    names = {}
    for row in rows:
        if row["kind"] == "decision":
            key = row
            continue
        if not "state" in row:
            continue
        s = row["state"]
        names.update(zip(s["enemyIds"], s["enemyNames"]))
        if row["kind"] == "spawn":
            origin = s["x"]
        if row["kind"] != "frame":
            continue
        hit = [q for q in row["contacts"] if names.get(q[0]) == "ForestKeeper"]
        ticks.append(
            [
                round(s["footX"] - origin, 4),
                s["hp"],
                int(s["evasion"]),
                s["motionClip"],
                row["key"],
                int(key["cancel_risk"]),
                int(key["held"]),
                key["eta"],
                int(row["loss"]),
                int(bool(hit)),
                int(any(z[3] for z in hit)),
                [
                    [
                        round(o["x"] - origin, 4),
                        round(o["y"] - s["footY"], 4),
                        round(o["vx"], 6),
                        round(o["vy"], 6),
                    ]
                    for o in s["orbs"]
                    if names.get(o["src"]) == "ForestKeeper"
                ],
                [k for k in row["killed"] if k < 3],
            ]
        )
    return ticks


def write_panel(folder):
    source = csvread(folder / "coast-episodes.csv")
    table = read(OUT / "coast/session.json")["trials"]
    pairs = []
    views = []
    by = {(r["name"], r["rep"], r["arm"]): r for r in source}
    for x in source:
        if not x["arm"].endswith("_hold"):
            continue
        a = x["arm"].removesuffix("_hold")
        y = by[x["name"], x["rep"], a]
        ix, iy = int(x["id"]), int(y["id"])
        p = dict(
            name=x["name"],
            rep=x["rep"],
            arm=a,
            base=iy,
            candidate=ix,
            exposed=int(x["risk"]) > 0 or int(y["risk"]) > 0,
            clean=int(x["clean"]) - int(y["clean"]),
            saved=float(y["loss"]) - float(x["loss"]),
            speed=int(y["frames"]) - int(x["frames"]),
        )
        pairs.append(p)
        l, r = gather(table[iy]), gather(table[ix])
        events = sorted(
            set([j for frames in (l, r) for j, f in enumerate(frames) if f[5] or f[8] or f[9]])
        )
        views.append(p | dict(left=l, right=r, focus=events[0] if events else 0))
    csvout(folder / "coast-pairs.csv", pairs)
    template = (ROOT / "calibration/v53/mechanism.html").read_text(encoding="utf8")
    views.sort(key=lambda x: (not x["exposed"], -abs(x["saved"]), x["candidate"]))
    (folder / "coast-replay.html").write_text(
        template.replace(
            "/*TRIALS*/", json.dumps(views, separators=(",", ":"), ensure_ascii=False)
        ),
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    write_panel(OUT)
