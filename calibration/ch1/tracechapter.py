"""Turn real observations into a compact, time-aligned fault inventory.
No use during action selection. Current contacts, health and sampled inputs only.
"""

from basech import *
from grade import mask
from journey import category


def observed_interactions(s):
    return [
        (q["category"], category(q), q["active"], q["interactive"], q["popup"])
        for q in obj(s)
        if q["active"] or q["interactive"]
    ]


def summarize(name, i):
    t = runs(name)[i]
    ref = dict(batch=name, id=i, status=t["status"])
    out = defaultdict(list)
    if not t.get("sha256"):
        return out
    last = None
    seen = set()
    actors = {}
    phase = None
    recent = None
    progress = 0
    pending = None
    elapsed = 0
    last_key = None
    performed = set()
    last_type = None
    options = None
    tick = 0
    current = None

    def add(field, **facts):
        out[field].append(
            ref
            | dict(t=tick, step=s.get("room"), chapter=s.get("chapter"), room=s.get("map"))
            | facts
        )

    for item in stream(batch(name) / t["file"]):
        if item["kind"] == "intro":
            continue
        if item["kind"] == "decision":
            current = item
            continue
        s = item.get("state")
        if s is None:
            continue
        tick += int(item["kind"] != "spawn")
        if item["kind"] == "error":
            add("errors", message=t.get("error"), sent=item["key"], held=s.get("held"))
            break
        token = (s["chapter"], s["room"], s["map"])
        if phase != token:
            phase = token
            seen = set()
            actors = {}
            options = None
            progress = tick
            performed = set()
            last_type = None
            add(
                "changes",
                hp=s["hp"],
                x=s["footX"],
                y=s["footY"],
                gold=s["gold"],
                inventory=s["items"],
                stage=s["stage"],
                node=s["node"],
                path=s["path"],
            )
        now_ob = tuple(observed_interactions(s))
        # Index object changes once. Per-frame coordinates are in the original.
        signature = tuple(sorted(now_ob))
        if options != signature:
            active = [o for o in obj(s) if o["interactive"] or o["active"]]
            add(
                "prompts",
                available=len(active),
                shown=sum(v["popup"] for v in active),
                labels=typed(
                    [
                        dict(
                            k=q["category"],
                            hint=category(q),
                            prompt=q["popup"],
                            x=round(q["x"], 3),
                            y=round(q["y"], 3),
                            name=q["name"],
                        )
                        for q in active
                    ]
                ),
            )
            options = signature
        entities_now = entities(s)
        for j, q in enumerate(entities_now):
            uid = q["uid"]
            if uid not in seen:
                add(
                    "actors",
                    uid=uid,
                    kind=q["kind"],
                    hp=q["hp"],
                    maxhp=q["maxhp"],
                    immune=q["immune"],
                    width=q["width"],
                    height=q["height"],
                    dx=q["dx"],
                    dy=q["dy"],
                )
                actors[uid] = q
                seen.add(uid)
                progress = tick
            previous = actors[uid]
            if (
                previous["clip"] != q["clip"]
                or previous["immune"] != q["immune"]
                or (q["age"] + 0.08 < previous["age"] and q["clip"])
            ):
                add(
                    "windup",
                    uid=uid,
                    kind=q["kind"],
                    clip=q["clip"],
                    progress=round(q["age"], 5),
                    hp=q["hp"],
                    face=q["face"],
                    x=q["x"],
                    y=q["y"],
                    delta_x=q["dx"],
                    delta_y=q["dy"],
                    immune=q["immune"],
                    action=s["enemyAction"][j],
                )
            actors[uid] = q
        if current:
            if (
                current["task"] != last_type
                or tick % 60 == 0
                or item.get("loss")
                or s.get("hp", 0) <= 0
            ):
                add(
                    "track",
                    task=current["task"],
                    nav=current["nav"],
                    code=current["code"],
                    held=s["held"],
                    x=round(s["footX"], 3),
                    y=round(s["footY"], 3),
                    vy=round(s["vy"], 3),
                    hp=s["hp"],
                    max_hp=s["maxHp"],
                    gold=s["gold"],
                    actors=s["enemyCount"],
                    visible=typed(Counter(s["enemyNames"])),
                    focus=current.get("slot"),
                    air=not s["grounded"],
                    clip=s["motionClip"],
                    blocked=s["blocked"],
                    ui=s["dialogue"],
                    cleared=s["cleared"],
                    idle=tick - progress,
                )
            last_type = current["task"]
            if (
                item["key"] == 98
                or item["key"] >= 10000
                or s.get("dialogue") != last.get("dialogue")
            ):
                add(
                    "buttons",
                    task=last_type,
                    key=item["key"],
                    mask=mask(item["key"]),
                    pressed=s["pressed"],
                    held=s["held"],
                    popup=typed([q["name"] for q in obj(last) if q["popup"]]),
                    dialogue=s.get("dialogue"),
                    blocked=s["blocked"],
                )
            for e in item["ledger"]["contacts"]:
                add(
                    "contacts",
                    **e,
                    damage_kind=actors.get(e["uid"], {}).get("kind", "unbound"),
                    task=current["task"],
                    nav=current["nav"],
                    foot_x=s["footX"],
                    foot_y=s["footY"],
                    pose=last.get("motionClip"),
                    ready=last["dashReady"],
                    cd=last["dashCd"],
                    previous=e.get("uid") in performed,
                )
                if e["damage"] > 0:
                    performed.add(e["uid"])
            for u, v, m, h, c in item["hits"]:
                a = actors.get(u, {})
                add(
                    "output",
                    target=u,
                    kind=a.get("kind"),
                    hp=v,
                    clip=c,
                    shot=h,
                    command=item["key"],
                    nav=current["nav"],
                    dx=a.get("dx"),
                    dy=a.get("dy"),
                    target_hp=a.get("hp"),
                )
                if v > 0:
                    progress = tick
            for e in s["events"]:
                if e["kind"] in ("death", "fire"):
                    add(
                        "resolution",
                        kind=e["kind"],
                        source=e["src"],
                        dest=e["dst"],
                        source_name=actors.get(e["src"], {}).get("kind"),
                        shot=e["shot"],
                        tag=e["tag"],
                        clip=e["clip"],
                        x=e["x"],
                        y=e["y"],
                    )
            if any(
                s.get(k) != last.get(k)
                for k in (
                    "hp",
                    "shield",
                    "maxHp",
                    "gold",
                    "items",
                    "essence",
                    "bones",
                    "quartz",
                    "bossKills",
                )
            ):
                add(
                    "resources",
                    loss=item["loss"],
                    gain=item["heal"],
                    hp=s["hp"],
                    cap=s["maxHp"],
                    shield=s["shield"],
                    gold=s["gold"],
                    items=typed(s["items"]),
                    essence=s.get("essence"),
                    bones=s["bones"],
                    quartz=s["quartz"],
                    boss_kills=s["bossKills"],
                )
        last = s
    return out


def write_index(name, tag="evidence"):
    dest = LOG / "diagnosis" / name / tag
    dest.mkdir(parents=True, exist_ok=False)
    tab = defaultdict(list)
    for t in runs(name):
        for k, values in summarize(name, t["id"]).items():
            tab[k].extend(values)
    for k, values in tab.items():
        if values:
            csvout(dest / (k + ".csv"), values)
    print(name, "indexed", {k: len(v) for k, v in tab.items()})


if __name__ == "__main__":
    write_index(*sys.argv[1:])
