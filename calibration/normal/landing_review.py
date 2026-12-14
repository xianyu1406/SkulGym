"""Shadow only. Compare timing against logged motion over the next few ticks.
Geometry is the recorded opportunity, not a simulated alternative reward.
"""

from basech import *
from control55 import observed
from control_replay import hide
from arena_lab import read_zone
from air_window import before_landing
from chapter import guard
from collections import Counter


def test(case, folder):
    n, i, r = case.split("/")
    v = runs(n, False)[int(i)]
    p = batch(n) / v["file"]
    assert sha(p) == v["sha256"] and v["status"] not in ("technical", "active")
    z = next(a for a in v["regions"] if a["room"] == int(r))
    recent = []
    candidates = []
    starts = []
    clock = Counter()
    for step, raw, d, e in read_zone(p, z):
        t = step - 1
        s = observed(hide(raw))
        recent = [v for v in recent if t - v["t"] <= 14]
        if d.get("t") == t and d["task"] == "fight":
            local = d.copy()
            alt = before_landing(s, local)
            if (
                alt
                and alt[0] != d["code"]
                and d.get("defense", "none") in ("none", "preserve", "keep_landing")
            ):
                guard(alt[0])
                record = local["swing_window"] | dict(
                    t=t, old=d["code"], new=alt[0], kind=alt[1], landed=False, in_range=False
                )
                recent.append(record)
                candidates.append(record)
        if any(
            q["src"] == s["playerId"] and q["kind"] == "start" and q["clip"] == "JumpAttack"
            for q in e["state"]["events"]
        ):
            if d["nav"] == "descending_strike":
                starts.append(
                    dict(
                        t=t,
                        old=d["code"],
                        earlier=[t - v["t"] for v in recent if 1 <= t - v["t"] <= 12 and v["main"]],
                    )
                )
        for plan in recent:
            elapsed = t - plan["t"]
            if elapsed > 4:
                continue
            if s["grounded"]:
                plan["landed"] = True
            if elapsed in (3, 4):
                q = next((q for q in entities(s) if q["uid"] == plan["victim"]), None)
                if (
                    q
                    and not plan["landed"]
                    and not q["immune"]
                    and -0.26 <= q["dx"] * s["facing"] <= 1.64
                    and -1.89 <= q["dy"] < 0.43
                ):
                    plan["in_range"] = True
    seal(
        folder / (case.replace("/", "-") + ".json"),
        dict(raw=v["sha256"], shadow=candidates, old=starts),
    )
    print(
        case,
        len(candidates),
        sum(q["in_range"] for q in candidates),
        len(starts),
        sum(bool(q["earlier"]) for q in starts),
        flush=True,
    )


if __name__ == "__main__":
    dest = LOG / "regression" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    seal(dest / "source.json", manifest([Path(__file__), BASE / "air_window.py"]))
    for src in sys.argv[2:]:
        test(src, dest)
