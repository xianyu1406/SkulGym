"""Audit attack geometry and public animation cues from historical runs.
Raw callbacks label targets only. The game-time controller never imports this file.
"""

from basech import *
from collections import Counter, defaultdict
from arena_lab import read_zone


def traces(arg, kind):
    n, i = arg.split("/")
    v = runs(n, False)[int(i)]
    f = batch(n) / v["file"]
    assert v["status"] not in ("technical", "active") and sha(f) == v["sha256"]
    for z in v["regions"]:
        if kind not in z["actor_types"]:
            continue
        modes = {}
        anchors = {}
        for t, pre, d, e in read_zone(f, z):
            s = e["state"]
            before = {q["uid"]: q for q in entities(pre) if q["kind"] == kind}
            for q in entities(s):
                if q["kind"] != kind:
                    continue
                key = q["uid"]
                pivot = anchors.setdefault(key, {})
                if key not in modes or modes[key] != q["clip"]:
                    pivot[q["clip"]] = (t, s["footX"], s["footY"], q["x"], q["y"], q["face"])
                    modes[key] = q["clip"]
            for a in s["events"]:
                uid = a["src"]
                if uid not in before or a["kind"] != "sweep":
                    continue
                b = before[uid]
                clip = a["clip"]
                action = clip.split("_")[0].split("(")[0]
                origin = anchors[uid].get(action)
                start = anchors[uid].get(action + "(Ready)")
                contact = next((r for r in e["ledger"]["contacts"] if r["uid"] == uid), {})
                x, y = a["x"], a["y"]
                box = a["box"]
                aim = (box[0] + box[2]) / 2 if box else None
                yield dict(
                    source=arg,
                    room=z["room"],
                    t=t,
                    uid=uid,
                    role=kind,
                    clip=clip,
                    old=b["clip"],
                    age=b["age"],
                    prior=t - start[0] if start else None,
                    elapsed=t - origin[0] if origin else None,
                    move=a["move"],
                    shape=a["shape"],
                    front=(pre["footX"] - x) * a["dir"],
                    height=pre["footY"] - y,
                    dir=a["dir"],
                    ex=x,
                    ey=y,
                    player=pre["footX"],
                    left=box[0] - x if box else None,
                    right=box[2] - x if box else None,
                    top=box[3] - y if box else None,
                    aim=aim,
                    offset=aim - origin[1] if aim and origin else None,
                    prior_offset=aim - start[1] if aim and start else None,
                    loss=contact.get("damage", 0),
                    barrier=contact.get("absorbed", 0),
                    dodge=int(contact.get("evaded", False)),
                    ready=pre["dashReady"],
                    player_action=pre["motionClip"],
                    vote=d.get("defense", "none"),
                )


if __name__ == "__main__":
    dest = LOG / "timings" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    names = sys.argv[3:]
    seal(dest / "inputs.json", dict(inputs=names, label=sys.argv[2], program=sha(Path(__file__))))
    for arg in names:
        results = []
        seen = set()
        paid = set()
        for q in traces(arg, sys.argv[2]):
            key = (q["t"], q["uid"], q["clip"], q["left"], q["right"], q["top"])
            if key not in seen:
                stamp = (q["t"], q["uid"])
                if stamp in paid:
                    q.update(loss=0, barrier=0, dodge=0)
                paid.add(stamp)
                results.append(q)
                seen.add(key)
        if results:
            csvout(dest / (arg.replace("/", "-") + ".csv"), results)
        print(
            arg,
            len(results),
            Counter(r["clip"] for r in results),
            round(sum(r["loss"] for r in results), 1),
            flush=True,
        )
