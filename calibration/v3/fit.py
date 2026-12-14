"""Estimate contact geometry from casts, durations from clip edges and command thresholds from probes."""

from collections import defaultdict
from statistics import median

from data import CFG, OUT, ROOT, load, motion, read, write


def measure():
    ts = list(load("fit", "fit")) + list(load("extra", "fit")) + list(load("natural", "fit"))
    byname = defaultdict(list)
    for t in ts:
        byname[t.case["name"]].append(t)
    stats = {}
    params = read(ROOT / "configs/v2/motion.json")
    params.update(
        combat=1,
        repeat=1,
        horizon=3600,
        width=30000,
        height=14000,
        spawn_jitter=0,
        spawn_x=15000,
        boss_spawn_x=23500,
        boss_hp=41,
        boss_half=750,
        boss_h=1700,
        targets=1,
        ledge1_y=0,
        ledge2_y=0,
        player_half=268,
        player_h=854,
        boss_speed=54,
        enemy_range=3560,
        enemy_wind=45,
        enemy_period=107,
        swipe_dmg=7,
        chase_ticks=39,
        stagger=0,
        protection=0,
    )

    def event(t, kind, clip=None):
        return [i for i, e in t.emitted(kind) if clip is None or motion(e) == clip]

    for tag, name, clip in [
        ("a", "solo9", "AttackA"),
        ("b", "double", "AttackB"),
        ("air", "flight1", "JumpAttack"),
        ("throw", "solo12", "Skill"),
        ("recall", "link10", "Skill_Reborn"),
    ]:
        selected = byname[name]
        lengths = [event(t, "end", clip)[0] - event(t, "start", clip)[0] for t in selected]
        stats[clip] = dict(observed_ticks=lengths)
        params[tag + "_ticks"] = int(median(lengths))
        if tag in ("throw", "recall"):
            continue
        boxes = []
        ages = []
        amounts = []
        for t in ts:
            for i, e in t.emitted("cast"):
                if motion(e) != clip or not e["hasBox"]:
                    continue
                start = max(x for x in event(t, "start", clip) if x <= i)
                ages.append(i - start + 1)
                left, b, right, h = e["box"]
                sides = [(v - e["x"]) * e["dir"] for v in (left, right)]
                boxes.append([-min(sides), e["y"] - b, h - e["y"], max(sides)])
            for _, e in t.emitted("health"):
                if e["clip"] == clip and not e["crit"] and e["amount"] > 0:
                    amounts.append(e["amount"])
        params[tag + "_cast"] = int(median(ages))
        for suffix, col in zip(
            ("back", "down", "up", "front"), zip(*boxes, strict=True), strict=True
        ):
            params[tag + "_" + suffix] = round(median(col) * 1000)
        params[tag + "_damage"] = round(median(amounts))
        stats[clip].update(cast_ages=ages, damage=amounts, n_boxes=len(boxes))

    def transition(a, b):
        values = {}
        for t in ts:
            if t.group != "transition" or t.case["prev"] != a or t.case["next"] != b:
                continue
            x = event(t, "start")
            values[t.case["gap"]] = x[1] - x[0] if len(x) > 1 else None
        return values

    a2 = transition(9, 9)
    params["chain_a"] = min(n for n in a2.values() if n)
    params["buffer_ticks"] = params["chain_a"] - min(k for k, n in a2.items() if n)
    b2 = {}
    for t in ts:
        if t.group == "chain3":
            starts = event(t, "start")
            gap = int(t.case["name"].removeprefix("third"))
            if len(starts) > 2:
                b2[gap] = starts[2] - starts[1]
    params["chain_b"] = min(b2.values())
    params["b_buffer"] = params["chain_b"] - min(b2)
    stats["B_to_A"] = b2
    params["throw_cancel"] = min(n for n in transition(12, 6).values() if n)
    stats["cancel"] = {
        str(a) + "_" + str(b): transition(a, b)
        for a, b in [(9, 9), (9, 3), (9, 6), (9, 12), (6, 9), (12, 6), (12, 9)]
    }
    throw = byname["solo12"][0]
    params["fire_at"] = event(throw, "fire")[0]
    params["head_flight"] = event(throw, "despawn")[0] - params["fire_at"]
    params["skill_cd"] = round(1 / (1 - throw.states[1]["skill1Cd"]))
    r = byname["link10"][0]
    when = event(r, "start", "Skill_Reborn")[0]
    params["recall_cd"] = round(1 / (1 - r.states[when]["skill2Cd"]))
    stats["head_travel"] = [
        round(o["x"] - throw.states[0]["x"], 6)
        for s in throw.states
        for o in s["orbs"]
        if o["src"] == throw.player
    ]
    stats["crit"] = [
        dict(crit=e["crit"], amount=e["amount"], base=e["baseValue"], clip=e["clip"])
        for t in ts
        for j, e in t.emitted("health")
        if e["canCrit"]
    ]
    values = [
        e["amount"]
        for t in ts
        for j, e in t.emitted("health")
        if e["key"] == "Projectile" and not e["crit"]
    ]
    stats["head_damage"] = values
    if values:
        params["head_damage"] = int(median(values))
    air = [t for t in ts if t.group == "ranged"]
    v = [abs(o["vx"]) for t in air for s in t.states for o in s["orbs"] if "Arrow" in o["name"]]
    stats["arrow_speed_per_tick"] = float(median(v))
    stats["timing_model"] = "motion start to cast inclusive. No response is represented by null."
    stats["assumptions"] = [
        "Two stable Ent slots. No autonomous full map or camera.",
        "Use noncritical median damage. Critical frequency and multiplier not established.",
        "Per-actor cooldown and knockback approximations. Skill landing away from home platform not calibrated.",
        "Attack cancel gates below sampled intervals and ranged enemy AI are provisional.",
    ]
    stats["samples"] = len(ts)
    write(OUT / "parameters.json", stats)
    write(CFG / "entry.json", params)
    params.update(spawn_x=5000, boss_spawn_x=8500, target2_x=11750, targets=2)
    write(CFG / "targets.json", params | dict(combat=2))
    write(CFG / "ent.json", params | dict(combat=3))
    write(
        CFG / "archer.json",
        params
        | dict(
            combat=4,
            targets=1,
            boss_spawn_x=18583,
            boss_hp=21,
            bolt_speed=round(median(v) * 1000),
            bolt_y=782,
            bolt_damage=7,
            bolt_radius=257,
            enemy_period=230,
            enemy_wind=60,
        ),
    )
    write(CFG / "training.json", params | dict(repeat=4, combat=3, spawn_jitter=360))
    print(len(ts), params)


if __name__ == "__main__":
    measure()
