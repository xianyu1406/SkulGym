"""Immutable task targets and positive death receipts for any visible species."""

from common54 import *
from navigation54 import gates


def receipt(pre, s, types):
    actor = pre["playerId"]
    hits = []
    incoming = []
    died = set()
    lethal = set()
    hp = {}
    started = False
    dash = False
    cast = False
    alerts = []
    for e in s["events"]:
        a, b = e["src"], e["dst"]
        tag = (a, b, e["move"], e["shot"])
        if e["kind"] == "death" and e["dead"] and a != actor:
            died.add(a)
        if e["kind"] == "start" and a == actor:
            dash |= e["tag"] == "Dash"
            started |= e["tag"] == "BasicAttack"
        if e["kind"] == "cast" and a == actor:
            cast = True
        if e["kind"] in ("fire", "cast") and a != actor:
            alerts.append([a, e["move"], e["shot"], e["kind"]])
        if e["kind"] == "prehp":
            hp[tag] = e["hp"]
        if e["kind"] != "health":
            continue
        before = hp.pop(tag, None)
        if before is None:
            continue
        diff = max(0, before - e["hp"])
        if a == actor and diff > 0 and e["amount"] > 0:
            hits.append([b, diff, e["move"], e["shot"], e["clip"]])
            if e["hp"] == 0:
                lethal.add(b)
        if b == actor:
            incoming.append(
                [
                    a,
                    diff,
                    e["move"],
                    e["shot"],
                    types.get(a, "unknown"),
                    bool(e["evading"]),
                    bool(e["immune"]),
                ]
            )
    loss = max(0, pre["hp"] - s["hp"], s["taken"] - pre["taken"], sum(q[1] for q in incoming))
    missing = loss - sum(q[1] for q in incoming)
    if missing:
        incoming.append([0, missing, 0, 0, "unknown", False, False])
    return dict(
        deaths=sorted(died & lethal),
        unverified=sorted(died ^ lethal),
        loss=loss,
        incoming=incoming,
        hits=hits,
        dealt=sum(q[1] for q in hits),
        dash=dash,
        attack=started,
        player_cast=cast,
        hostile=alerts,
    )


def exit_state(s):
    g = gates(s)
    return dict(
        empty=bool(s["cleared"]),
        remaining=s["enemyCount"],
        active=any(v["active"] for v in g),
        interactive=any(v["interactive"] and v["active"] for v in g),
        popup=any(v["popup"] for v in g),
        signal=bool(
            s["cleared"]
            and not s["enemyCount"]
            and any(v["active"] and v["interactive"] for v in g)
        ),
    )


def grade(t):
    status = t.get("status")
    valid = status not in ("technical", "invalid", "binding", "aborted")
    success = bool(valid and t.get("goal_tick") and t.get("alive_goal"))
    return dict(
        valid=valid,
        success=success,
        clean=success and not t.get("goal_loss"),
        confirmed=bool(t.get("exit_confirmed")),
    )
