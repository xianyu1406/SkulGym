"""Produce a real encounter timeline. No hard-coded enemy names, boss maps or locations.
Track species, positive damage, animation phase and position to diagnose unknown actions.
"""

from basech import *
from inspectch import sample
from statistics import median


def quantile(v, f=0.5):
    return None if not v else round(float(np.quantile(v, f)), 4)


def timeline(name, index):
    trial = runs(name)[index]
    prefix = dict(batch=name, id=index)
    track = {}
    frames = defaultdict(list)
    book = defaultdict(list)
    samples = defaultdict(list)
    alerts = {}
    carry = defaultdict(list)
    prev = None
    phases = {}
    recent = []
    for t, s, d, f in sample(name, index, None):
        nxt = f["state"]
        phase = (s["room"], s["chapter"], s["map"])
        if not s["map"] or not s["playerId"]:
            continue
        if prev != phase:
            prev = phase
            history = defaultdict(list)
            old_health = {}
            start = {}
        framebase = prefix | dict(room=s["room"], map=s["map"], frame=t)
        roster = {v["uid"]: v for v in entities(s)}
        positions = {}
        for j, (u, v) in enumerate(roster.items()):
            ref = phase + (u,)
            if ref not in track:
                track[ref] = framebase | dict(
                    uid=u,
                    type=v["kind"],
                    full=v["maxhp"],
                    first_hp=v["hp"],
                    width=v["width"],
                    height=v["height"],
                    min_dist=1e6,
                    low=v["hp"],
                    hits=0,
                    dealt=0,
                    contact=0,
                    loss=0,
                    immobile=0,
                    immune=0,
                    visible=0,
                )
            m = track[ref]
            m.update(
                last=t,
                last_hp=v["hp"],
                low=min(m["low"], v["hp"]),
                min_dist=min(m["min_dist"], math.hypot(v["dx"], v["dy"])),
            )
            m["immune"] += v["immune"]
            m["visible"] += 1
            m["immobile"] += int(abs(v["vx"]) < 0.03 and abs(v["vy"]) < 0.03)
            box = s["enemyBoxes"][4 * j : 4 * j + 4]
            moving = s["enemyAction"][j]
            entry = dict(
                actor=u,
                type=v["kind"],
                clip=v["clip"],
                op=moving,
                progress=v["age"],
                dx=v["dx"],
                dy=v["dy"],
                x=v["x"],
                y=v["y"],
                hp=v["hp"],
                is_locked=v["immune"],
                left=box[0],
                bottom=box[1],
                right=box[2],
                top=box[3],
            )
            positions[u] = entry
            previous = history[u][-1] if history[u] else None
            if (
                not previous
                or previous["clip"] != v["clip"]
                or v["age"] + 0.07 < previous["progress"]
                or previous["op"] != moving
            ):
                start[u] = t
                book["changes"].append(framebase | entry)
                if v["clip"]:
                    alerts[ref] = (v["clip"], t)
            elif v["clip"] and 0.001 < v["age"] - previous["progress"] < 0.12:
                samples[v["kind"], v["clip"]].append(1 / (v["age"] - previous["progress"]))
            if t % 6 == 0 or previous and previous["hp"] != v["hp"]:
                book["pose"].append(
                    framebase
                    | entry
                    | dict(
                        playerx=s["footX"],
                        playery=s["footY"],
                        health=s["hp"],
                        motion=s["motionClip"],
                        ready=s["dashReady"],
                    )
                )
            if previous and previous["hp"] != v["hp"]:
                book["hp"].append(
                    framebase
                    | entry
                    | dict(
                        before=previous["hp"],
                        delta=round(v["hp"] - previous["hp"], 4),
                        mode=s["motionClip"],
                    )
                )
            history[u].append(entry)
        for ev in nxt["events"]:
            if ev["kind"] not in ("start", "cast", "end", "fire", "death"):
                continue
            if ev.get("src") == s["playerId"]:
                continue
            src = ev["src"]
            item = framebase | dict(
                event=ev["kind"],
                actor=src,
                aim=ev.get("dst"),
                origin=track.get(phase + (src,), {}).get("type", "unbound"),
                name=ev.get("key"),
                clip=ev.get("clip"),
                role=ev.get("tag"),
                move=ev.get("move"),
                shot=ev.get("shot"),
                x=ev.get("x"),
                y=ev.get("y"),
            )
            book["actions"].append(item)
        for uid, loss, k, shot, source in f.get("hits", []):
            q = phase + (uid,)
            if q in track:
                track[q]["hits"] += 1
                track[q]["dealt"] += loss
            box = positions.get(uid, {})
            book["attacks"].append(
                framebase
                | dict(
                    actor=uid,
                    hp=loss,
                    move=k,
                    cast=source,
                    shot=shot,
                    target=track.get(q, {}).get("type"),
                    px=s["footX"],
                    py=s["footY"],
                    facing=s["facing"],
                    target_pose=typed(box),
                    mode=s["motionClip"],
                    air=not s["grounded"],
                )
            )
        for item in f["ledger"]["contacts"]:
            uid = item["uid"]
            q = phase + (uid,)
            if q in track:
                track[q]["contact"] += 1
                track[q]["loss"] += item["damage"]
            candidates = sorted(
                [(u, v) for u, v in positions.items() if v["clip"]],
                key=lambda z: (0 if z[0] == uid else 1, abs(z[1]["dx"]) + abs(z[1]["dy"])),
            )[:5]
            book["impacts"].append(
                framebase
                | dict(
                    source=uid,
                    type=track.get(q, {}).get("type", "unbound"),
                    bound=q in track,
                    channel=item["channel"],
                    loss=item["damage"],
                    shield=item["absorbed"],
                    evaded=item["evaded"],
                    px=s["footX"],
                    py=s["footY"],
                    vx=s["vx"],
                    vy=s["vy"],
                    on_ground=s["grounded"],
                    ready=s["dashReady"],
                    cooldown=s["dashCd"],
                    mode=s["motionClip"],
                    intent=d["nav"],
                    active=typed(
                        [
                            (
                                v["type"],
                                u,
                                v["clip"],
                                round(v["progress"], 3),
                                t - start[u],
                                round(v["dx"], 2),
                                round(v["dy"], 2),
                            )
                            for u, v in candidates
                        ]
                    ),
                )
            )
            if q in track and uid in roster and roster[uid]["clip"]:
                z = roster[uid]
                carry[z["kind"], z["clip"]].append(
                    (item["damage"], item["evaded"], t - start[uid], z["age"], z["dx"], z["dy"])
                )
    book["roster"] = list(track.values())
    for (k, motion), ds in samples.items():
        hits = carry[k, motion]
        book["stages"].append(
            prefix
            | dict(
                type=k,
                motion=motion,
                n_deltas=len(ds),
                period=quantile(ds),
                raw_hit_count=len(hits),
                hp=sum(a[0] for a in hits),
                evaded=sum(a[1] for a in hits),
                first=min((a[2] for a in hits), default=None),
                last=max((a[2] for a in hits), default=None),
                median=quantile([a[2] for a in hits]),
                impact_phases=typed([round(a[3], 4) for a in hits]),
            )
        )
    return book


def index(name, episode):
    log = LOG / "encounter" / name / str(episode)
    log.mkdir(parents=True, exist_ok=False)
    a = timeline(name, int(episode))
    for n, data in a.items():
        if data:
            csvout(log / (n + ".csv"), data)
    print(
        name,
        episode,
        len(a["roster"]),
        "entities",
        len(a["impacts"]),
        "contacts",
        len(a["attacks"]),
        "positive damage events",
    )


if __name__ == "__main__":
    index(sys.argv[1], sys.argv[2])
