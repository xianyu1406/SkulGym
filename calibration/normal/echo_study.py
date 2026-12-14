"""Inspect public cast velocity and independent per-contact timing labels."""

from basech import *
from collections import Counter, defaultdict, deque
from arena_lab import read_zone


def study(src, dest):
    n, i, r = src.split("/")
    v = runs(n, False)[int(i)]
    f = batch(n) / v["file"]
    assert sha(f) == v["sha256"] and v["status"] not in ("active", "technical")
    z = next(q for q in v["regions"] if q["room"] == int(r))
    trace = {}
    modes = {}
    labels = []
    for tick, s, d, e in read_zone(f, z):
        t = tick - 1
        for q in entities(s):
            uid = q["uid"]
            if q["clip"] not in ("Attack4(re)", "Attack3(Ready)", "Attack3"):
                modes.pop(uid, None)
                continue
            if (
                uid not in modes
                or q["clip"] != modes[uid]["clip"]
                or (q["age"] or 0) < modes[uid]["last"] - 0.1
            ):
                modes[uid] = dict(
                    start=t,
                    clip=q["clip"],
                    first=q["age"],
                    end=t,
                    last=0,
                    uid=uid,
                    travel=round(q["dx"], 2),
                    elevation=round(q["y"], 2),
                    hits=[],
                    signals=[],
                    alerts=Counter(),
                )
                trace[str(t) + "-" + str(uid)] = modes[uid]
            m = modes[uid]
            m.update(end=t, last=q["age"] or 0)
            if d.get("t") == t and d.get("defense", "none") != "none":
                m["alerts"][d.get("defense")] += 1
            for event in e["state"]["events"]:
                if event["src"] != uid or event["kind"] not in ("cast", "fire"):
                    continue
                m["signals"].append([tick - m["start"], event["key"], event["shape"]])
            for h in e["ledger"]["contacts"]:
                if h["uid"] != uid or not (h["damage"] or h["absorbed"] or h["evaded"]):
                    continue
                j = dict(
                    t=tick,
                    dt=tick - m["start"],
                    clip=q["clip"],
                    phase=q["age"],
                    dx=q["dx"],
                    dy=q["dy"],
                    loss=h["damage"],
                    absorb=h["absorbed"],
                    evade=h["evaded"],
                    channel=h["channel"],
                    shape=h["shape"],
                    shot=h["shot"],
                    dash=s["dashReady"],
                    state=s["motionClip"],
                    heroY=s["footY"],
                    guard=d.get("defense"),
                    nav=d.get("nav"),
                    key=d.get("code"),
                )
                m["hits"].append(len(labels))
                labels.append(j)
    rec = [q for q in trace.values() if q["end"] > q["start"] and q["first"] is not None]
    for q in rec:
        q["rate"] = (q["last"] - q["first"]) / (q["end"] - q["start"])
    seal(
        dest / (src.replace("/", "-") + ".json"), dict(sha=v["sha256"], segments=rec, events=labels)
    )
    print(
        src,
        len(rec),
        Counter((q["clip"], round(q["rate"], 4)) for q in rec),
        len(labels),
        round(sum(j["loss"] for j in labels)),
        flush=True,
    )


if __name__ == "__main__":
    output = LOG / "timings" / sys.argv[1]
    output.mkdir(parents=True, exist_ok=False)
    seal(
        output / "files.json",
        manifest([Path(__file__), BASE / "intercept.py", BASE / "arena_lab.py"]),
    )
    for z in sys.argv[2:]:
        study(z, output)
