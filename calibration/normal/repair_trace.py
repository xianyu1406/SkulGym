"""Confirm a fix reaches a previously aborted state through unchanged inputs.
No claim about what would happen after that frame is made here."""

from basech import *
from chapter import Director
from control_replay import hide


def prefix(n, i):
    v = runs(n)[i]
    p = batch(n) / v["file"]
    assert v["status"] == "technical" and sha(p) == v["sha256"]
    t = 0
    d = None
    with gzip.open(p, "rb") as f:
        for line in f:
            step = json.loads(line)
            if step["kind"] == "spawn":
                a = Director(
                    hide(step["state"]), {"arm": v["arm"], "entry": "entry", "panel": v["panel"]}
                )
            elif step["kind"] == "decision":
                d = step
            elif step["kind"] == "frame":
                q, k = a.select()
                assert k == step["key"], (t, d, q)
                if q:
                    assert d and q["code"] == d["code"] and q["task"] == d["task"]
                d = None
                t += 1
                _, end = a.tick(k, hide(step["state"]))
                assert not end
            else:
                raise ValueError("not an input-time fault")
    assert t == v["frames"]
    decision, button = a.select()
    assert decision and decision["t"] == t and getattr(a.aim, "price_context", None) is None
    return dict(
        batch=n,
        i=i,
        source=sha(p),
        error=v["error"],
        checked=t,
        action=button,
        task=decision["task"],
        nav=decision["nav"],
        reached=True,
    )


if __name__ == "__main__":
    target = LOG / "regression" / sys.argv[2]
    target.mkdir(parents=True, exist_ok=False)
    n = sys.argv[1]
    evidence = manifest(
        [BASE / f for f in ["repair_trace.py", "journey.py", "rewards.py", "loadout.py"]]
    )
    seal(target / "checks.json", evidence)
    for v in sorted(runs(n), key=lambda q: q.get("frames", 0)):
        q = prefix(n, v["id"])
        seal(target / f"{v['id']}.json", q)
        print(typed(q), flush=True)
