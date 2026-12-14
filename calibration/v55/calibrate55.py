"""Estimate time to damage using only development observations and actual health edges."""

from common55 import *


def calibrate(dest):
    samples = []
    for t in trials("D0"):
        frames = 0
        previous = {}
        for r in stream(OUT / "D0" / t["file"]):
            if r["kind"] != "frame":
                continue
            s = r["state"]
            frames += 1
            actors = entities(s)
            for o in actors:
                k = o["uid"]
                old = previous.get(k)
                previous[k] = o
                if (
                    not old
                    or o["clip"] != old["clip"]
                    or not o["clip"].startswith("Attack")
                    or o["age"] <= old["age"]
                ):
                    continue
                for u, loss, move, shot, kind, evade, immune in r["incoming"]:
                    if u != k or shot or not loss:
                        continue
                    samples.append(
                        dict(
                            actor=kind,
                            clip=o["clip"],
                            frame=frames,
                            id=t["id"],
                            loss=loss,
                            dx=abs(o["dx"]),
                            dy=abs(o["dy"]),
                            progress=o["age"],
                            period=round(1 / (o["age"] - old["age"])),
                        )
                    )
    csvout(dest / "measured.csv", samples)
    rules = {}
    for meta, part in group(samples, "actor", "clip"):
        if len(part) < 3:
            continue
        rules[meta["actor"] + "/" + meta["clip"]] = dict(
            n=len(part),
            period=int(np.median([a["period"] for a in part])),
            progress=float(np.median([a["progress"] for a in part])),
            dx=round(max(a["dx"] for a in part) + 0.55, 3),
            dy=round(max(1.25, max(a["dy"] for a in part) + 0.5), 3),
        )
    write(dest / "moves.json", rules)
    print(rules)


if __name__ == "__main__":
    calibrate(CFG)
