"""Comparisons to immutable recordings, not simulated wins or saves."""

from basech import *
from journey import view, observed
from impact_field import Impacts, config
from control_replay import hide
from ch1_stride import Continuity
from arena_lab import read_zone
from collections import deque, Counter
from types import SimpleNamespace as T
from chapter import guard
from terrain import Graph


def check(n, i, folder):
    v = runs(n, False)[i]
    src = batch(n) / v["file"]
    assert sha(src) == v["sha256"] and v["status"] not in ("technical", "active")

    def run(z):
        c = Impacts()
        mem = deque(maxlen=30)
        a = T(g=Graph(), stride=Continuity())
        for step, b, d, e in read_zone(src, z):
            t = step - 1
            p = view(hide(b))
            s = observed(p)
            a.g.trace(p, t)
            if d["t"] == t:
                a.g.update(s, t)
                if d["task"] == "fight":
                    tallies["fight"] += 1
                    hints = c.warnings(s, t)
                    if hints:
                        tallies["warn"] += 1
                    now = (
                        d["code"],
                        d.get("defense", "none"),
                        d.get("eta", 0),
                        d.get("impact", False),
                    )
                    act = c.decide(s, t, d.copy(), a, now)
                    if act:
                        guard(act[0])
                    diff = bool(act and act[0] != d["code"])
                    if diff:
                        tallies["changed"] += 1
                        votes[act[1]] += 1
                    mem.append((t, hints, diff, act[1] if diff else ""))
            roster = {q["uid"]: q for q in entities(s)}
            for h in e["ledger"]["contacts"]:
                q = roster.get(h["uid"])
                if not q or q["kind"] not in config()["actors"] or h["shot"]:
                    continue
                if not (h["damage"] or h["absorbed"] or h["evaded"]):
                    continue
                alerts = [
                    (step - at, r["role"], r["eta"], change, action)
                    for at, signals, change, action in mem
                    for r in signals
                    if r["uid"] == h["uid"] and 1 <= step - at <= 26
                ]
                near = [a for a in alerts if abs(a[0] - a[2]) <= 5]
                rows.append(
                    dict(
                        t=step,
                        clip=q["clip"],
                        kind=q["kind"],
                        room=z["room"],
                        hp=h["damage"],
                        shield=h["absorbed"],
                        evade=int(h["evaded"]),
                        prior=d.get("defense"),
                        early=max((a[0] for a in alerts), default=0),
                        timing=max((a[0] for a in near), default=0),
                        proposed=next((a[-1] for a in reversed(alerts) if a[3] and a[0] >= 3), ""),
                    )
                )
            post = view(hide(e["state"]))
            c.observe(s, observed(post), step)
            a.stride.receipt(post, step, e)

    tallies = Counter()
    votes = Counter()
    rows = []
    for z in v["regions"]:
        if z["kind"] == ("mid" if "--arena" in sys.argv else "combat") and set(
            z["actor_types"]
        ) & set(config()["actors"]):
            run(z)
    out = folder / (n + "-" + str(i))
    if rows:
        csvout(out.with_suffix(".csv"), rows)
    seal(out.with_suffix(".json"), dict(raw=v["sha256"], counts=tallies, votes=votes))
    paid = [r for r in rows if r["hp"] + r["shield"]]
    print(
        n,
        i,
        len(paid),
        round(sum(h["hp"] for h in paid)),
        sum(h["early"] >= 3 for h in paid),
        sum(h["timing"] >= 3 for h in paid),
        sum(bool(h["proposed"]) for h in paid),
        tallies,
        flush=True,
    )


if __name__ == "__main__":
    out = LOG / "regression" / sys.argv[1]
    out.mkdir(exist_ok=False, parents=True)
    seal(
        out / "scripts.json",
        manifest([BASE / "impact_review.py", BASE / "impact_field.py", CONF / "impact02.json"]),
    )
    for q in sys.argv[2:]:
        if q == "--arena":
            continue
        n, i = q.split("/")
        check(n, int(i), out)
