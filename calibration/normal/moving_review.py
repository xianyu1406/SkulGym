"""Compare the camera-projected hazard channel before and after admission."""

from basech import *
from arena_lab import read_zone
from control_replay import hide
from journey import view, observed
from terrain import Graph
from ch1_stride import Continuity
from collections import Counter, deque
from types import SimpleNamespace as T
from moving_field import MovingField
from chapter import guard


def check(n, i, r, dir):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert sha(f) == v["sha256"] and v["status"] not in ("active", "technical")
    room = next(z for z in v["regions"] if z["room"] == r)
    inst = MovingField()
    a = T(g=Graph(), stride=Continuity())
    events = []
    stamp = deque(maxlen=55)
    use = Counter()
    seen = set()
    exposures = 0
    for step, raw, d, e in read_zone(f, room):
        t = step - 1
        full = view(hide(raw))
        s = observed(full)
        a.g.trace(full, t)
        if d["t"] == t:
            a.g.update(s, t)
            if inst.objects:
                exposures += 1
                seen.update(inst.objects)
                old = (d["code"], d.get("defense", "none"), d.get("eta", 0), d.get("impact", False))
                plan = d.copy()
                alt = inst.choose(s, t, plan, a, old)
                changed = alt and alt[0] != old[0]
                if changed:
                    guard(alt[0])
                    use[alt[1]] += 1
                stamp.append(
                    (
                        t,
                        plan.get("mobile_field", {}).get("alert", {}).get("uid"),
                        alt[1] if changed else "",
                    )
                )
        for h in e["ledger"]["contacts"]:
            if h["shot"] or h["uid"] in s["enemyIds"]:
                continue
            if not (h["damage"] or h["evaded"] or h["absorbed"]):
                continue
            x, y = h["event_x"], h["event_y"]
            keys = [
                uid
                for uid, q in inst.objects.items()
                if abs(q["x"] + q["v"] * (step - q["t"]) - x) < 0.22
                and (abs(q["y"] - y) < 0.2 if q["kind"] == "energy" else abs(q["high"] - y) < 0.32)
            ]
            lead = [(step - j, k) for j, u, k in stamp if u in keys and 1 <= step - j <= 24]
            events.append(
                dict(
                    t=step,
                    src=h["uid"],
                    amount=h["damage"],
                    evaded=h["evaded"],
                    matches=keys,
                    proposals=lead,
                )
            )
        post = view(hide(e["state"]))
        a.stride.receipt(post, step, e)
        inst.observe(post, step)
    print(
        n,
        i,
        r,
        len(seen),
        exposures,
        len(events),
        sum(bool(e["matches"]) for e in events),
        sum(bool(e["proposals"]) for e in events),
        sum(any(z[1] for z in e["proposals"]) for e in events),
        use,
        flush=True,
    )
    seal(
        dir / f"{n}-{i}-{r}.json",
        dict(
            observations=sorted(seen),
            inputs=exposures,
            contacts=events,
            choices=use,
            raw=v["sha256"],
        ),
    )


if __name__ == "__main__":
    out = LOG / "regression" / sys.argv[1]
    out.mkdir(exist_ok=False, parents=True)
    seal(
        out / "source.json",
        manifest([Path(__file__), BASE / "moving_field.py", BASE / "mechanisms.py"]),
    )
    for arg in sys.argv[2:]:
        n, i, r = arg.split("/")
        check(n, int(i), int(r), out)
