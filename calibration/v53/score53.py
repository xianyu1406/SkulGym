"""Predeclared scoring, separate per-window forecasts from distinct physical projectile threats."""

from common53 import *
from audit53 import audit, measure, danger
from threat53 import actors, arrival
from score52 import world
from flight53 import parse, paths, range_check


def arrivals(s, o, velocity):
    x = o["x"] - s["footX"]
    y = o["y"] - s["footY"]
    return [
        arrival(x, y, o["vx"] - dx, o["vy"], s["halfWidth"], s["bodyHeight"], n=12)
        for dx in (0, velocity, -1 / 12, 1 / 12)
    ]


def score(phase, t, nets):
    tape = audit(phase, t, nets)
    m = measure(phase, t, tape)
    key = dict(phase=phase, id=t["id"], seed=t["seed"], name=t["name"], arm=t["arm"], rep=t["rep"])
    stats = Counter()
    detail = []
    volleys = []
    risks = []
    calls = []
    after = []
    if not m["valid"]:
        return m, detail, volleys, risks, calls, after, tape
    data = list(stream(OUT / phase / t["file"]))
    states, zero, tracks, hits, starts = parse(t, data)
    frames = states[zero + 1 :]
    s0 = states[zero]
    ids = t["ids"]
    D = tape["decisions"]
    fs = tape["frames"]
    assert len(fs) == len(frames)
    names = {}
    dead = set()
    history = []
    for s in states[: zero + 1]:
        names.update(zip(s["enemyIds"], s["enemyNames"]))
    damage = {}
    contacts = set()
    other = set()
    windows = defaultdict(list)
    ongoing = {}
    transitions = set()
    early_inst = set()
    mixed = set()
    for j, (s, f) in enumerate(zip(frames, fs)):
        old = states[j + zero]
        names.update(zip(s["enemyIds"], s["enemyNames"]))
        before = len(dead)
        history.append(before)
        killed, events, total = hp_events(s, ids, names)
        assert abs(f["loss"] - total) < 1e-6 and killed == f["killed"]
        wind, cover = danger(tape["initial"] if not j else fs[j - 1])
        if j % 4 == 0:
            d = D[j // 4]
            vx = (old["footX"] - states[zero + j - 4]["footX"]) / 4 if j else 0
            span = fs[j : j + 4]
            cmd = d["code"]
            accept = (
                any(v["dash"] for v in span)
                if 6 <= cmd < 9
                else any(v["swing"] for v in span)
                if cmd >= 9
                else False
            )
            if cmd in (1, 2):
                accept = (span[-1]["x"] - old["x"] + states[0]["x"]) * (
                    1 if cmd == 2 else -1
                ) > 0.015
            if cmd == 0:
                accept = None
            calls.append(
                key
                | dict(
                    tick=j,
                    phase_deaths=before,
                    base=d["original"],
                    code=cmd,
                    choice=d["choice"],
                    changed=d["changed"],
                    eta=d["eta"],
                    ready=old["dashReady"],
                    left=d["safe_left"],
                    right=d["safe_right"],
                    blocked=old["blocked"],
                    accepted=accept,
                    melee=bool(cover),
                    dash=any(a["dash"] for a in span),
                    loss=sum(a["loss"] for a in span),
                    attack=any(a["swing"] for a in span),
                )
            )
            for k, b in tracks.items():
                o = next((v for i, v in b["values"] if i == j + zero), None)
                if o is None:
                    continue
                static, trend, left, right = arrivals(old, o, vx)
                w = dict(
                    tick=j,
                    dead_before=before,
                    ready=old["dashReady"],
                    melee=bool(cover),
                    static=static,
                    trend=trend,
                    left=left,
                    right=right,
                    changed=d["changed"],
                    code=cmd,
                    base=d["original"],
                )
                windows[k].append(w)
                if static and cover:
                    mixed.add(k)
                if static and not old["dashReady"]:
                    early_inst.add(k)
        for ev in events:
            src, shot = ev["src"], ev["shot"]
            if ev["cause"] == "keeper":
                k = next(
                    (k for k, u in hits.items() if k[:2] == (src, shot) and u == zero + j + 1), None
                )
                if k is not None:
                    contacts.add(k)
                    damage[k] = ev["amount"]
                    if cover:
                        mixed.add(k)
                    if not old["dashReady"]:
                        early_inst.add(k)
            else:
                other.add((j, src, ev["move"]))
            if ev["amount"]:
                stats[ev["cause"]] += ev["amount"]
                stats[ev["cause"] + str(before)] += ev["amount"]
                stats["loss" + str(before)] += ev["amount"]
                stats["first_" + ev["cause"]] = stats["first_" + ev["cause"]] or j + 1
            detail.append(key | dict(tick=j + 1, stage=before, melee=bool(cover), **ev))
        dead.update(k for k in killed if k < 3)
        if before != len(dead):
            for k, b in tracks.items():
                if any(i == j + zero + 1 for i, v in b["values"]):
                    transitions.add(k)
    assert sum(stats[k] for k in ["keeper", "target", "extra", "other", "unknown"]) == m["loss"]
    for k, b in tracks.items():
        records = b["values"]
        hit = hits.get(k)
        if not records:
            continue
        i, v = records[0]
        last = records[-1][0]
        if last < zero and (hit is None or hit <= zero):
            continue
        h = hit - zero if hit is not None and hit > zero else 0
        prefix = key | dict(src=k[0], shot=k[1], generation=k[2], move=b["move"])
        observed = windows[k]
        alarms = [w for w in observed if w["static"] and (not h or w["tick"] < h)]
        hazard = bool(alarms or h)
        for w in observed:
            follow = h - w["tick"]
            label = (
                "contact"
                if 0 < follow <= 12
                else "negative"
                if len(fs) - w["tick"] >= 12
                else "censored"
            )
            risks.append(
                prefix | w | dict(label=label, loss=damage.get(k, 0) if label == "contact" else 0)
            )
        if hazard:
            stats["threat"] += 1
            stats["threat_after1"] += any(q["dead_before"] >= 1 for q in alarms) or bool(
                h and history[h - 1] >= 1
            )
            stats["threat_after2"] += any(q["dead_before"] >= 2 for q in alarms) or bool(
                h and history[h - 1] >= 2
            )
        stats["alarmed"] += bool(alarms)
        stats["overlap_loss"] += damage.get(k, 0) if k in mixed else 0
        stats["unavailable_loss"] += damage.get(k, 0) if k in early_inst else 0
        stats["hit"] += int(damage.get(k, 0) > 0)
        stats["dodged"] += int(
            bool(h)
            and any(
                r["tick"] == h
                and r["src"] == k[0]
                and r["shot"] == k[1]
                and r["evading"]
                and not r["amount"]
                for r in detail
            )
        )
        stats["no_contact"] += bool(alarms and not h and len(fs) - alarms[0]["tick"] >= 12)
        stats["ended_flying"] += int(last == len(states) - 1)
        stats["swap_threat"] += int(hazard and k in transitions)
        stats["warned_changes"] += int(any(q["changed"] for q in alarms))
        path = paths(states, b)
        _, xy, pos, pred, err = path
        checks = []
        for series in (pos, pred):
            dist = range_check(xy, series, 1)
            check = np.flatnonzero(dist <= 0.30)
            checks.append(int(check[0]) + i - zero if len(check) else None)
        volleys.append(
            prefix
            | dict(
                start=b["start"] - zero if b["start"] is not None else None,
                fire=b["issued"] - zero if b["issued"] is not None else None,
                first=i - zero,
                last=last - zero,
                source_x=b["owner_x"],
                source_y=b["owner_y"],
                height=b["owner_y"] - states[i]["footY"] if b["owner_y"] is not None else None,
                visible=len(records),
                seen=len(observed),
                unknown_box=int(not v["w"] or not v["h"]),
                x=v["x"],
                y=v["y"],
                vx=v["vx"],
                vy=v["vy"],
                speed=math.hypot(v["vx"], v["vy"]),
                predicted=checks[1],
                recorded=checks[0],
                max_err=err,
                alarm=len(alarms),
                lead=h - alarms[0]["tick"] if alarms and h else None,
                contact=h or None,
                loss=damage.get(k, 0),
                mixed=int(k in mixed),
                relay=int(k in transitions),
                inflight=int(last == len(states) - 1),
                cooldown=int(k in early_inst),
                disappearance=None if last == len(states) - 1 else last - zero + 1,
                gaps=sum(b0 - a0 != 1 for (a0, _), (b0, _) in zip(records, records[1:])),
                after_owner=sum(k[0] not in states[u]["enemyIds"] for u, o in records),
            )
        )
    stats.update(
        dict(
            orb_contacts=len(contacts),
            mixed=len(mixed),
            cooldown=len(early_inst),
            orb_decisions=sum(bool(z["eta"]) for z in calls),
            key_edits=sum(z["changed"] for z in calls),
            accepted=sum(z["changed"] and bool(z["accepted"]) for z in calls),
            dash_changes=sum(z["changed"] and z["dash"] for z in calls),
            melee_contacts=len(other),
            triggers=len(contacts) + len(other),
        )
    )
    for name in ["target", "extra", "keeper", "other", "unknown"]:
        for suffix in ("", "0", "1", "2"):
            m[name + suffix] = stats[name + suffix]
        m["first_" + name] = stats["first_" + name] or None
    for name in (
        "loss0 loss1 loss2 threat threat_after1 threat_after2 alarmed overlap_loss unavailable_loss hit dodged no_contact ended_flying swap_threat warned_changes orb_contacts mixed cooldown orb_decisions key_edits accepted dash_changes melee_contacts triggers"
    ).split():
        m[name] = stats[name]
    m["opportunities"] = m["threat"] + len(other)
    m["melee_loss"] = m["target"] + m["extra"]
    m["any_mixed"] = int(bool(mixed))
    m["flight_at_switch"] = int(bool(transitions))
    m["tracker"] = tape["tracker"]
    if phase == "follow":
        for j, row in enumerate([a for a in data if a["kind"] == "after"], 1):
            s = row["state"]
            after.append(
                key
                | dict(
                    tick=j,
                    hp=s["hp"],
                    taken=s["taken"],
                    attack=sum(e["kind"] == "cast" for e in s["events"]),
                    **world(s),
                )
            )
    return m, detail, volleys, risks, calls, after, tape


def needs_more():
    meta = read(OUT / "exam/session.json")
    check(meta)
    shots = Counter()
    for t in meta["trials"]:
        if t["seed"] != 17 or t["status"] not in ("clean", "damaged", "timeout", "dead"):
            continue
        alarms = set()
        mapping = {}
        for r in stream(OUT / "exam" / t["file"]):
            if r["kind"] == "decision":
                alarms.update((w[0], w[1]) for w in r["watch"] if 0 < w[3] <= 12)
            if "state" in r:
                s = r["state"]
                mapping.update(zip(s["enemyIds"], s["enemyNames"]))
                if r["kind"] == "frame":
                    alarms.update(
                        (e["src"], e["shot"])
                        for e in s["events"]
                        if e["kind"] == "health"
                        and e["dst"] == s["playerId"]
                        and mapping.get(e["src"]) == "ForestKeeper"
                    )
        shots[t["arm"]] += len(alarms)
    run = sum(shots.values()) < 30 or any(shots[a] < 4 for a in read(OUT / "protocol.json")["arms"])
    print(dict(shots), run)
    return dict(counts=dict(shots), supplement=run)


if __name__ == "__main__":
    selection = needs_more()
    write(OUT / "supplement-decision.json", selection)
