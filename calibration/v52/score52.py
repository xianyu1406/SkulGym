"""Offline and online evidence. A disappearing or renamed object is never a confirmed kill."""


def bind(s):
    ids = []
    if len(set(s["enemyIds"])) != len(s["enemyIds"]):
        return []
    for i, name in enumerate(s["enemyNames"]):
        dx, dy = s["enemies"][13 * i : 13 * i + 2]
        if name == "Ent" and abs(dy) < 0.15:
            ids.append((abs(dx), dx, s["enemyIds"][i]))
    return [x[-1] for x in sorted(ids)]


def damage(s, ids, prev):
    me = s["playerId"]
    dead = set()
    lethal = set()
    pre = {}
    dealt = [0.0] * len(ids)
    contacts = []
    dash = False
    swing = 0
    cast = False
    hits = []
    for e in s["events"]:
        kind, src, dst = e["kind"], e["src"], e["dst"]
        tag = (src, dst, e["move"], e["shot"])
        if src == me and kind == "start":
            if e["tag"] == "Dash":
                dash = True
            if e["tag"] == "BasicAttack":
                swing = 1 if e["clip"] == "AttackA" else 2
        if src == me and kind == "cast":
            cast = True
        if kind == "death" and src in ids and e["dead"]:
            dead.add(ids.index(src))
        if kind == "prehp":
            pre[tag] = e["hp"]
        if kind == "health":
            delta = max(0, pre.pop(tag, e["hp"]) - e["hp"])
            if dst == me:
                contacts.append([src, e["move"], delta, bool(e["evading"]), bool(e["immune"])])
            if src == me and delta > 0 and e["amount"] > 0:
                hits.append(dst)
                if dst in ids:
                    k = ids.index(dst)
                    dealt[k] += delta
                    if e["hp"] == 0:
                        lethal.add(k)
    loss = max(0, prev["hp"] - s["hp"], s["taken"] - prev["taken"], sum(x[2] for x in contacts))
    return dict(
        killed=sorted(dead & lethal),
        dealt=dealt,
        unverified=sorted(dead ^ lethal),
        dash=dash,
        swing=swing,
        cast=cast,
        hits=hits,
        contacts=contacts,
        loss=loss,
    )


def world(s):
    gates = [
        s["objects"][6 * i : 6 * i + 6]
        for i in range(len(s.get("objectNames", [])))
        if s["objects"][6 * i + 5]
    ]
    accessible = any(a[2] and a[3] for a in gates) if gates else None
    return dict(
        remaining=s["enemyCount"],
        wave=bool(s["cleared"]),
        exit=accessible,
        clear=bool(s["cleared"] and s["enemyCount"] == 0 and accessible),
    )
