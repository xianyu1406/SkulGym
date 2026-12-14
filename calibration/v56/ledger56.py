"""Health is the ordered HP path. The engine counter is an independent receipt.

A shield delta outside a matched contact is a resource change, not proof of a hit.
No residual is assigned to an invented actor.
"""

from collections import defaultdict, deque
from math import isclose


def account(pre, after):
    uid = pre["playerId"]
    debit = credit = absorb = outside = 0.0
    hp = pre["hp"]
    shield = pre["shield"]
    observations = []
    pending = defaultdict(deque)
    gaps = 0
    lethal = False
    loose = 0
    without = 0.0

    def sync(h, z, contact=False):
        nonlocal hp, shield, debit, credit, absorb, outside, gaps, without
        lost = max(hp - h, 0.0)
        used = max(shield - z, 0.0)
        debit += lost
        credit += max(h - hp, 0.0)
        if contact:
            absorb += used
        else:
            outside += z - shield
            if lost:
                gaps += 1
                without += lost
        hp = h
        shield = z

    for i, e in enumerate(after["events"]):
        if e["kind"] not in ("prehp", "health") or e["dst"] != uid:
            continue
        key = e["src"], e["move"], e["shot"]
        if e["kind"] == "prehp":
            sync(e["hp"], e["shield"])
            pending[key].append((i, e))
            continue
        if not pending[key]:
            loose += 1
            sync(e["hp"], e["shield"])
            continue
        j, p = pending[key].popleft()
        h, z = hp, shield
        if not isclose(p["hp"], h, abs_tol=1e-6) or not isclose(p["shield"], z, abs_tol=1.0e-6):
            loose += 1
        sync(e["hp"], e["shield"], True)
        damage = max(0.0, h - hp)
        used = max(0.0, z - shield)
        lethal |= bool(damage and hp == 0 and e.get("dead"))
        observations.append(
            dict(
                start=j,
                finish=i,
                uid=key[0],
                move=key[1],
                shot=key[2],
                channel=e.get("key", ""),
                shape=e.get("shape", ""),
                event_x=e.get("x"),
                event_y=e.get("y"),
                before=h,
                after=hp,
                shield0=z,
                shield1=shield,
                damage=damage,
                absorbed=used,
                evaded=bool(e.get("evading")),
                immune=bool(e.get("immune")),
                dead=bool(e.get("dead")),
            )
        )
    identity = after["playerId"] != uid
    if not identity:
        sync(after["hp"], after["shield"])
    raw = after["taken"] - pre["taken"]
    delta = raw - debit - absorb
    unmatched = loose + sum(map(len, pending.values()))
    excess = delta if lethal and not unmatched and not gaps and delta > 0 and not identity else 0.0
    return dict(
        damage=debit,
        heal=credit,
        shield=absorb,
        overflow=excess,
        residual=delta - excess,
        taken=raw,
        untied=without,
        unmatched=unmatched,
        shield_outside=outside,
        identity=int(identity),
        contacts=observations,
    )


def receipt(before, after, seen):
    """Correct player attribution while retaining legacy outgoing combat fields."""
    from evidence54 import receipt as outgoing

    base = outgoing(before, after, seen)
    a = account(before, after)
    inc = [
        [
            x["uid"],
            x["damage"],
            x["move"],
            x["shot"],
            seen.get(x["uid"], "unknown"),
            x["evaded"],
            x["immune"],
        ]
        for x in a["contacts"]
    ]
    base.update(incoming=inc, loss=a["damage"], heal=a["heal"], ledger=a)
    return base
