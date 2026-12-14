"""Raw events are the source of truth. Slot order is always the order at spawn."""

from shared5 import switch_history
from grading import attacks


def world(s):
    gates = []
    for i, name in enumerate(s.get("objectNames") or []):
        fields = s["objects"][6 * i : 6 * i + 6]
        if fields[5]:
            gates.append(dict(name=name, interactable=bool(fields[2]), activated=bool(fields[3])))
    accessible = any(g["interactable"] and g["activated"] for g in gates) if gates else None
    count = s["enemyCount"]
    return dict(
        map=s["map"],
        room=s["room"],
        stage=s["stage"],
        node=s["node"],
        path=s["path"],
        wave_empty=bool(s["cleared"]),
        enemy_count=count,
        ids=s["enemyIds"],
        names=s["enemyNames"],
        exit_available=accessible,
        gates=gates,
        exit_types=s.get("exitTypes"),
        outcome=s["outcome"],
        room_confirmed=bool(s["cleared"] and count == 0 and accessible),
    )


def ordered(raw, slot):
    return raw if slot == 0 else raw | dict(objects=raw["objects"][::-1])


def callbacks(frame, ids):
    me = frame["player"]
    dealt = [0.0, 0.0]
    loss = 0.0
    pre = {}
    death = 0
    lethal = 0
    foreign = []
    for e in frame["events"]:
        src, dst = e["src"], e["dst"]
        key = src, dst, e["move"], e["shot"]
        if e["kind"] == "death" and e["dead"] and src in ids:
            death |= 1 << ids.index(src)
        if e["kind"] == "prehp":
            pre[key] = e["hp"]
        if e["kind"] != "health" or (src != me and dst != me):
            continue
        hp = pre.pop(key, None)
        if hp is None:
            continue
        delta = max(0, hp - e["hp"])
        if dst == me and delta:
            loss += delta
            if src not in ids:
                foreign.append(dict(source=src, loss=delta, move=e["move"]))
        if src == me and dst in ids and hp > 0 and delta > 0 and e["amount"] > 0:
            slot = ids.index(dst)
            dealt[slot] += delta
            if e["hp"] == 0:
                lethal |= 1 << slot
    return dict(
        dealt=dealt, kills=death & lethal, unverified=death ^ lethal, foreign=foreign, hp_loss=loss
    )


class Track:
    """Resolve both instance IDs once. Hold missing actors as unknown for 4 ticks."""

    def __init__(self, ids, priority):
        if len(ids) != 2 or len(set(ids)) != 2 or priority not in (0, 1):
            raise ValueError("binding")
        self.ids = list(ids)
        self.slot = priority
        self.dead = 0
        self.absent = [0, 0]

    def update(self, frame, history):
        evidence = callbacks(frame, self.ids)
        frame.update(evidence)
        frame["before"] = self.slot
        self.dead |= evidence["kills"]
        issue = "unattributed" if evidence["unverified"] else None
        for i, v in enumerate(self.ids):
            ids = frame["world"]["ids"]
            if self.dead & (1 << i):
                frame["actors"][i]["hp"] = 0
                frame["visible"]["objects"][i] = None
            elif v not in ids or frame["visible"]["objects"][i] is None:
                self.absent[i] += 1
                frame["actors"][i]["missing"] = True
                if self.absent[i] > 4:
                    issue = "lost_binding"
            else:
                self.absent[i] = 0
                if frame["world"]["names"][ids.index(v)] != "Ent":
                    issue = "lost_binding"
        if self.dead in (1, 2) and self.dead & (1 << self.slot):
            self.slot = 1 - self.slot
            history.previous = switch_history(history.previous)
        frame["after"] = self.slot
        frame["lost"] = list(self.absent)
        return issue


def score(slot, frames, limit, lead=0, reason=None):
    death = [None, None]
    observed = 0
    first = None
    remaining = None
    hit = None
    switch = None
    hp = None
    wind = None
    loss = post = early = external = 0.0
    exchange = False
    dmg = [0.0, 0.0]
    post_foreign = 0.0
    multiple = 0
    seen_out = []
    priority = slot
    died = False
    for j, f in enumerate(frames, 1):
        assert f["before"] == priority
        mask = f["kills"]
        amount = f["loss"]
        loss += amount
        foreign = sum(v["loss"] for v in f["foreign"])
        external += foreign
        if j <= lead:
            early += amount
        if first is not None:
            post += amount
            post_foreign += foreign
            if hit is None and f["dealt"][1 - first_slot] > 0:
                hit = j
        for k in range(2):
            dmg[k] += f["dealt"][k]
            if mask & (1 << k):
                assert f["dealt"][k] > 0 and death[k] is None
                death[k] = j
        observed |= mask
        if mask and first is None:
            first = j
            first_slot = 0 if mask & 1 else 1
            survivor = f["actors"][1 - first_slot]
            remaining = survivor["hp"] if mask != 3 and not survivor.get("missing") else None
            wind = bool(survivor["wind"]) if mask != 3 else False
        if death[slot] == j:
            hp = f["hp"]
        if observed in (1, 2) and observed & (1 << priority):
            priority = 1 - priority
            switch = j
        assert f["after"] == priority
        if mask and amount > 0:
            exchange = True
        if f["hp"] <= 0:
            died = True
        if len(f["enemy_casts"]) >= 2:
            multiple += 1
        if "world" in f and f["world"]["room_confirmed"]:
            seen_out.append(j)
    technical = reason in (
        "technical",
        "unattributed",
        "lost_binding",
        "invalid_start",
        "aborted",
        "room_changed",
    )
    both = observed == 3
    victory = both and not died and not technical
    outcome = reason or (
        "player_dead" if died else ("damaged" if loss else "clean") if both else "timeout"
    )
    target = death[slot]
    other = death[1 - slot]
    route = (
        "same_tick"
        if both and target == other
        else "switch"
        if switch
        else "other_first"
        if other
        else "no_kill"
    )
    end = max(death) if both else None
    f = frames[-1] if frames else {}
    w = f.get("world", {})
    metrics = attacks(frames)
    return dict(
        status=outcome,
        technical=technical,
        kill=bool(victory),
        both=both,
        clean=bool(victory and loss == 0),
        by360=bool(victory and end <= 360),
        world360=bool(victory and end <= 360 + lead),
        target=target,
        other=other,
        first=first,
        second=end,
        route=route,
        switched=bool(switch),
        switch_frame=switch,
        interior_switch=bool(switch and switch % 4),
        switch_remain=remaining if switch else None,
        survivor_hp=remaining,
        survivor_wind=wind,
        priority_hp=hp,
        next_hit=hit,
        hit_delay=hit - first if first and hit else None,
        finish_delay=end - first if end and first else None,
        alive=not died,
        exchange=exchange,
        loss=loss,
        post_loss=post,
        after_switch=post if switch else 0.0,
        early_loss=early,
        external=external,
        post_external=post_foreign,
        frames=len(frames),
        aligned_end=end - lead if end else None,
        bound0=dmg[0],
        bound1=dmg[1],
        double_cast=multiple,
        missing_frames=sum(any(a.get("missing") for a in r["actors"]) for r in frames),
        wave_empty=w.get("wave_empty"),
        exit_available=w.get("exit_available"),
        remaining=w.get("enemy_count"),
        room_confirmed=bool(seen_out) if w else None,
        limit=limit,
        **metrics,
    )
