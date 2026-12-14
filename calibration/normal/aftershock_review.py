"""Audit enemy after-effects. A changed action isn't an observed evasion."""

from basech import *
from aftershock import Aftershock
from arena_lab import read_zone
from terrain import Graph
from journey import observed, view
from control_replay import hide
from ch1_stride import Continuity
from types import SimpleNamespace as T
from chapter import guard


def cases(n, i):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert sha(f) == v["sha256"] and v["status"] not in ("active", "technical")
    for room in v["regions"]:
        if "DarkOgre" not in room["actor_types"]:
            continue
        m = Aftershock()
        a = T(g=Graph(), stride=Continuity())
        pending = {}
        for step, raw, d, e in read_zone(f, room):
            t = step - 1
            full = view(hide(raw))
            s = observed(full)
            a.g.trace(full, t)
            if d.get("t") == t:
                a.g.update(s, t)
                if m.zones:
                    plan = d.copy()
                    prior = (
                        d["code"],
                        d.get("defense", "none"),
                        d.get("eta", 0),
                        d.get("impact", False),
                    )
                    option = m.avoid(s, t, plan, a, prior)
                    label = plan.get("aftershock")
                    if label and label["uid"] in pending:
                        record = pending[label["uid"]]
                        record.setdefault("warn", t)
                        if option and option[0] != prior[0]:
                            guard(option[0])
                            record.setdefault("alternative", t)
                            record.setdefault("why", option[1])
            nxt = view(hide(e["state"]))
            m.observe(s, observed(nxt), step)
            for uid, p in m.zones.items():
                if uid not in pending:
                    pending[uid] = dict(
                        source=n,
                        i=i,
                        room=room["room"],
                        native=step,
                        uid=uid,
                        x=p["x"],
                        y=p["y"],
                        pred=p["due"],
                    )
            for event in nxt["events"]:
                uid = event["src"]
                if (
                    uid not in pending
                    or event["kind"] != "cast"
                    or not event["hasBox"]
                    or event["key"] != "InstantAttack2"
                ):
                    continue
                q = pending[uid]
                if step <= q["native"] or q.get("actual"):
                    continue
                x, b, r, h = event["box"]
                q.update(
                    actual=step,
                    elapsed=step - q["native"],
                    center_error=(x + r) / 2 - q["x"],
                    base_error=b - q["y"],
                    span=r - x,
                    high=h - b,
                    in_range=int(x - 0.27 < s["footX"] < r + 0.27 and b - 0.86 < s["footY"] < h),
                    prior=d["nav"],
                    defense=d.get("defense"),
                    paid=0,
                    shield=0,
                    evaded=0,
                )
                for hit in e["ledger"]["contacts"]:
                    if hit["uid"] == uid:
                        q.update(
                            paid=hit["damage"], shield=hit["absorbed"], evaded=int(hit["evaded"])
                        )
            a.stride.receipt(nxt, step, e)
        yield from pending.values()


if __name__ == "__main__":
    dest = LOG / "regression" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    seal(dest / "files.json", manifest([BASE / "aftershock.py", Path(__file__)]))
    for k in sys.argv[2:]:
        n, i = k.split("/")
        rows = list(cases(n, int(i)))
        seal(dest / (n + "-" + i + ".json"), rows)
        print(
            k,
            len(rows),
            Counter(r.get("elapsed") for r in rows),
            sum(r.get("paid", 0) for r in rows),
            sum(1 for r in rows if r.get("alternative") and r.get("paid")),
            sum(1 for r in rows if r.get("paid")),
            flush=True,
        )
