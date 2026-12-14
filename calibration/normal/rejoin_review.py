"""Verify that visible opportunities can interrupt travel recovery.
The first discrepant service input is recorded, never interpreted as a faster win.
"""

from basech import *
from terrain import Deck, Graph, side, sign
from pressure import approach_on_flat
from ch1_stride import Continuity
from arena_lab import read_zone
from journey import observed, view
from advance import Corridor
from handoff import Clearing
from chapter import guard
from types import SimpleNamespace as T
from control_replay import hide


def check(src, folder):
    n, i, room = src.split("/")
    v = runs(n, False)[int(i)]
    f = batch(n) / v["file"]
    assert v["status"] not in ("technical", "active") and sha(f) == v["sha256"]
    z = next(k for k in v["regions"] if k["room"] == int(room))
    guide = Clearing()
    signals = Counter()
    first = {}
    a = T(
        stride=Continuity(),
        g=Graph(),
        options={"early_service": True, "release_recovery": True},
        catalogue=read(CONF / "item-catalogue.json")["items"],
    )
    for step, raw, d, e in read_zone(f, z):
        s = view(hide(raw))
        t = step - 1
        a.g.trace(s, t)
        if d["t"] == t:
            a.g.update(s, t)
            mark = d.copy()
            if d["task"] == "fight":
                q = next((x for x in entities(s) if x["uid"] == d.get("slot")), None)
                if (
                    q
                    and d["nav"].startswith("recover_")
                    and s["grounded"]
                    and a.g.current
                    and not q["immune"]
                    and q["hp"] >= 1
                    and abs(q["dy"]) < 0.98
                    and abs(q["dx"]) < 1.5
                    and s["rays"][side(sign(q["dx"]))] > 0.56
                    and a.g.current.inside(q["x"], 0.24)
                ):
                    rule = Corridor(a)
                    rule.until = t + 1
                    original = dict(task="fight", base=9, slot=d["slot"], nav="melee")
                    probe = rule.redirect(observed(s), t, original)
                    assert probe.get("ended_recovery") and probe["nav"] == "melee"
                    if not s["motionClip"] and d["code"] in (0, 1, 2):
                        signals["idle_in_reach"] += 1
                        first.setdefault(
                            "idle_in_reach",
                            dict(t=t, code=d["code"], reason=d["nav"], dx=q["dx"], dy=q["dy"]),
                        )
                prior = (
                    d["code"],
                    d.get("defense", "none"),
                    d.get("eta", 0),
                    d.get("impact", False),
                )
                option = approach_on_flat(observed(s), t, mark, a, prior)
                if option:
                    guard(option[0])
                    signals["long_gap"] += 1
                    first.setdefault("long_gap", dict(t=t, code=d["code"], replacement=option))
            if (
                z["zero"]
                and t >= z["zero"]
                and not s["enemyCount"]
                and s["cleared"]
                and not s["blocked"]
                and "service" not in first
                and not e["transition"]
            ):
                new = guide.plan(hide(raw), t, a)
                if new["code"] != d["code"]:
                    first["service"] = dict(
                        t=t,
                        old=d["code"],
                        was=d["nav"],
                        now=new["code"],
                        reason=new["nav"],
                        delay=t - z["zero"],
                    )
        a.stride.receipt(view(hide(e["state"])), step, e)
    print(src, signals, first, flush=True)
    seal(
        folder / (src.replace("/", "-") + ".json"),
        dict(raw=v["sha256"], counts=signals, first=first),
    )


if __name__ == "__main__":
    dest = LOG / "regression" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    seal(
        dest / "source.json",
        manifest(
            [BASE / f for f in ("rejoin_review.py", "pressure.py", "advance.py", "handoff.py")]
        ),
    )
    for arg in sys.argv[2:]:
        check(arg, dest)
