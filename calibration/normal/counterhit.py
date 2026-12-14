"""Resolve a hit interrupted by a nested equipment response.
Preserve raw callbacks and change the attribution view only.
"""

import math


def for_accounting(state):
    events = state["events"]
    if not events:
        return state, None
    hero = state["playerId"]
    health = [
        (i, e)
        for i, e in enumerate(events)
        if e["dst"] == hero and e["kind"] in ("prehp", "health")
    ]
    if len(health) != 2:
        return state, None
    (i, a), (j, b) = health
    if a["kind"] != "prehp" or b["kind"] != "health" or a["move"] == b["move"]:
        return state, None
    if not all(events[k]["id"] < events[k + 1]["id"] for k in range(len(events) - 1)):
        return state, None
    if any(a[k] != b[k] for k in ("src", "dst", "shot", "tag", "key", "unity")):
        return state, None
    uid = a["src"]
    if not uid or uid == hero or a["shot"] or b["amount"] <= 0:
        return state, None
    cost = a["hp"] + a["shield"] - b["hp"] - b["shield"]
    if (
        b["hp"] > a["hp"]
        or b["shield"] >= a["shield"]
        or not math.isclose(cost, b["amount"], abs_tol=0.0001)
    ):
        return state, None
    start = [
        r
        for r in events[:i]
        if r["kind"] == "try"
        and r["src"] == uid
        and r["dst"] == hero
        and r["move"] == a["move"]
        and r["unity"] == a["unity"]
    ]
    if len(start) != 1:
        return state, None
    body = events[i + 1 : j]
    shock = [
        r
        for r in body
        if r["src"] == uid
        and r["kind"] == "start"
        and r["move"] == b["move"]
        and r["clip"].startswith("Hit")
        and r["unity"] == b["unity"]
    ]
    counter = [
        r
        for r in body
        if r["src"] == hero
        and r["dst"] == uid
        and r["tag"] == "Item"
        and r["kind"] in ("try", "prehp", "health")
    ]
    if len(shock) != 1 or [q["kind"] for q in counter] != ["try", "prehp", "health"]:
        return state, None
    if len({q["move"] for q in counter}) != 1 or any(q["unity"] != a["unity"] for q in counter):
        return state, None
    if not (
        counter[0]["id"] < shock[0]["id"] < counter[1]["id"]
        and counter[-1]["hp"] < counter[-2]["hp"]
    ):
        return state, None
    amended = list(events)
    amended[j] = b | dict(move=a["move"])
    return state | dict(events=amended), dict(
        before=a["id"],
        after=b["id"],
        effect=counter[-1]["id"],
        start=shock[0]["id"],
        attacker=uid,
        original=a["move"],
        new=b["move"],
        cost=cost,
    )
