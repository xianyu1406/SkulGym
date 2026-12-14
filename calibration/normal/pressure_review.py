"""Off-policy exposure check: retain the real sequence and compare only
proposals under its observations. Never score hypothetical health changes."""

from basech import *
from journey import view, observed
from chapter import guard
from arena_lab import read_zone
from pressure import Pressure
from collections import Counter
from control_replay import hide
from types import SimpleNamespace as T
from copy import deepcopy


def check(n, i, z, exposure=False):
    q = runs(n, False)[i]
    p = batch(n) / q["file"]
    assert q["sha256"] == sha(p)
    a = Pressure(account_threat=exposure)
    prior = ev = None
    previous = None
    changed_focus = []
    now = Counter()
    old = Counter()
    labels = Counter()
    when = {}
    first = None
    for tick, raw, d, r in read_zone(p, z):
        s = view(hide(raw))
        if prior:
            a.observe(prior, s, tick - 1, ev)
        prior = s
        ev = r
        if d.get("t") != tick - 1 or d["task"] != "fight":
            continue
        b = observed(s)
        order = d.get("candidates") or []
        roster = {q["uid"]: q for q in entities(b)}
        if not order or not all(row["uid"] in roster for row in order):
            continue
        pool = [roster[row["uid"]] for row in order]
        for q0 in pool:
            key = q0["uid"]
            if a.medical(key):
                when.setdefault(str(key) + "-support", tick - 1)
            if a.evidence[key]["hover"]:
                when.setdefault(str(key) + "-elevated", tick - 1)
        k = next((u for u, row in enumerate(pool) if row["uid"] == d["slot"]), None)
        if k is None:
            continue
        selected, roles = a.pick(b, tick - 1, pool, (k, deepcopy(order)), previous)
        plan = d.copy()
        plan.update(slot=pool[selected]["uid"])
        proposed = a.propose(
            b, tick - 1, plan, T(shot_ready=s["skill1Ready"], loose=s["hasLooseHead"])
        )
        if previous != plan["slot"]:
            changed_focus.append([tick - 1, plan["slot"]])
        previous = plan["slot"]
        old[d["slot"]] += 1
        now[plan["slot"]] += 1
        if proposed:
            guard(proposed[0])
            labels[proposed[1]] += 1
        if first is None and (plan["slot"] != d["slot"] or proposed and proposed[0] != d["base"]):
            first = tick - 1
    return dict(
        n=n,
        i=i,
        room=z["room"],
        raw=sha(p),
        first=first,
        recognized=when,
        old=old,
        candidate=now,
        actions=labels,
        exposure=exposure,
        trace=changed_focus[:30],
        transitions=max(0, len(changed_focus) - 1),
    )


if __name__ == "__main__":
    dest = LOG / "regression" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    seal(
        dest / "files.json",
        manifest(
            [BASE / x for x in ("pressure.py", "journey.py", "pressure_review.py", "intercept.py")]
        ),
    )
    exposure = "--pressure" in sys.argv
    for spec in (v for v in sys.argv[2:] if v != "--pressure"):
        n, i = spec.split("/")
        for z in runs(n, False)[int(i)]["regions"]:
            if z["kind"] == "mid":
                data = check(n, int(i), z, exposure)
                seal(dest / (spec.replace("/", "-") + "-" + str(z["room"]) + ".json"), data)
                print(typed(data), flush=True)
