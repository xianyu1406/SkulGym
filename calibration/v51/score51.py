"""V5.1 permits a choice only at an existing boundary with both actors present."""

from common51 import POLICIES
from grading import attacks


def score(slot, frames, decisions, limit=720, lead=0, reason=None):
    death = [None, None]
    observed = 0
    first = None
    remaining = None
    hit = None
    switch = None
    forced_from = None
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
        if (j - 1) % 4 == 0:
            decision = decisions[(j - 1) // 4]
            assert decision["t"] == j - 1
            if j == 1:
                assert decision["selected"] == priority
            else:
                assert decision["prior"] == priority
                if decision["selected"] != priority:
                    assert decision["active"] and observed == 0 and all(decision["available"])
                    priority = decision["selected"]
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
            forced_from = priority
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
        if first
        else "no_kill"
    )
    end = max(death) if both else None
    f = frames[-1] if frames else {}
    w = f.get("world", {})
    metrics = attacks(frames)
    changes = [d for d in decisions if d["active"]]
    active = len(changes)
    assert active == sum(bool(d["swap"]) for d in decisions[1:])
    reversals = sum(b["t"] - a["t"] <= 12 for a, b in zip(changes, changes[1:], strict=False))
    wasted = sum(
        (
            b["t"] - a["t"] <= 12
            and not a["changes_key"]
            and not any(any(r["dealt"]) for r in frames[a["t"] : b["t"]])
        )
        for a, b in zip(changes, changes[1:], strict=False)
    )
    return dict(
        active=active,
        forced=int(switch is not None),
        forced_from=forced_from,
        unchanged=sum(not d["changes_key"] for d in changes),
        changed=sum(d["changes_key"] for d in changes),
        category_change=sum(d["choices"][0] // 3 != d["choices"][1] // 3 for d in changes),
        rapid_return=reversals,
        ineffective_return=wasted,
        opportunities=sum(all(d["available"]) for d in decisions[1:]),
        multi=sum(min(r["dealt"]) > 0 for r in frames),
        multi_damage=sum(sum(r["dealt"]) for r in frames if min(r["dealt"]) > 0),
        health_drops=sum(sum(r["dealt"]) > 0 for r in frames),
        enemy_casts=sum(len(r["enemy_casts"]) for r in frames),
        contacts=sum(len(r["contacts"]) for r in frames),
        latest_danger=bool(wind and switch),
        danger_pass=bool(wind and switch and hit and victory and post == 0),
        hurt=bool(loss),
        max_hit=max((r["loss"] for r in frames), default=0),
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


def next_damage(decisions, frames):
    # Damage attribution is an outcome only, never an input.
    next_event = None
    out = {}
    for j in range(len(frames) - 1, -1, -1):
        dealt = frames[j]["dealt"]
        if any(dealt):
            next_event = (j + 1, dealt)
        if j % 4 == 0:
            d = decisions[j // 4]
            selected = d["selected"]
            if next_event:
                tick, pair = next_event
                out[j] = dict(
                    next_tick=tick,
                    next_a=pair[0],
                    next_b=pair[1],
                    next_multi=min(pair) > 0,
                    next_selected=pair[selected] > 0,
                    contact_delay=tick - j,
                )
            else:
                out[j] = dict(
                    next_tick=None,
                    next_a=0,
                    next_b=0,
                    next_multi=False,
                    next_selected=False,
                    contact_delay=None,
                )
    return out
