"""Cross-check observed health contacts against per-trial audit totals.
No contact inferred solely from a successful episode, a proximity or a model.
"""

import sys, gzip, json, csv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive, health
from collections import Counter


def project(name):
    labels = (
        "BigShuriken",
        "ArrowRain",
        "FlameFlower",
        "ArcherStatue",
        "LionStatue",
        "HomingPierce",
        "LowClassWizard",
        "SworAura",
        "Hero_EnergyBall",
    )
    return next((k for k in labels if k in name), None)


def sibling_shot(s, h):
    """A launch can be recorded after its first impact. Require a unique
    cast and projectile, same owner and frame and identical sensor name.
    This is kept separate from an explicit projectile ID on the hit.
    """
    if h["shot"] or not h["move"] or h["channel"] != "Projectile":
        return
    evidence = [e for e in s["events"] if e["src"] == h["uid"] and e["move"] == h["move"]]
    debits = [
        e for e in evidence if e["kind"] == "health" and e["dst"] == s["playerId"] and not e["shot"]
    ]
    births = [e for e in evidence if e["kind"] == "fire" and e["shot"]]
    if len(births) != 1 or len(debits) != 1:
        return
    launch = births[0]
    if launch["unity"] != debits[0]["unity"]:
        return
    bound = [
        p
        for p in s["orbs"]
        if p["src"] == h["uid"]
        and p["id"] == launch["shot"]
        and p["name"].split("(")[0] == launch["key"].split("(")[0]
    ]
    return bound[0]["id"] if len(bound) == 1 else None


def assess(arc, n, v):
    file = "reports-normal/runs/" + n + "/" + v["file"]
    assert v["status"] != "technical" and arc.hash(file) == v["sha256"]
    shots = {}
    launches = {}
    visits = Counter()
    hits = []
    d = {}
    count = 0
    prior = None
    origin = {}
    for z in v["regions"]:
        origin[z["room"]] = z.get("kind")
    with arc.open(file) as compressed, gzip.GzipFile(fileobj=compressed) as stream:
        for l in stream:
            if l.startswith(b'{"kind":"decision"'):
                d = json.loads(l)
                visits[d.get("nav")] += 1
                if d.get("defense") not in ("none", None):
                    visits[d["defense"]] += 1
                continue
            if l.startswith(b'{"kind":"spawn"'):
                prior = l
                continue
            if not l.startswith(b'{"kind":"frame"'):
                continue
            count += 1
            interested = b'"contacts":[{' in l
            pulse = any(
                x in l
                for x in (
                    b"BigShuriken",
                    b"Hunter_ArrowRain",
                    b"FlameFlowerProjectile",
                    b"StatueProjectile",
                )
            )
            if not pulse and not interested:
                prior = l
                continue
            e = json.loads(l)
            s = e["state"]
            area = s["room"]
            before = json.loads(prior)["state"] if interested else None
            for photo in (before, s) if before else (s,):
                for p in photo["orbs"]:
                    key = (photo["room"], p["id"])
                    shots[key] = p["name"].split("(")[0]
                    proj = project(shots[key])
                    if proj and p["src"] != photo["playerId"]:
                        z = launches.setdefault(
                            key,
                            dict(
                                batch=n,
                                i=v["id"],
                                chapter=photo["chapter"],
                                room=photo["room"],
                                id=p["id"],
                                uid=p["src"],
                                key=proj,
                                kind=shots[key],
                                first=photo["frame"],
                                last=photo["frame"],
                                contacts=0,
                                hp=0.0,
                                shield=0.0,
                                dodge=0,
                                attributed_same_frame=0.0,
                                same_frame_contacts=0,
                            ),
                        )
                        assert z["uid"] == p["src"] and z["last"] <= photo["frame"]
                        z["last"] = photo["frame"]
            if not interested:
                prior = l
                continue
            assert before["frame"] + 1 == s["frame"] == count
            balance, impacts, _, _ = health(before, s)
            assert abs(balance["loss"] - e["ledger"]["damage"]) < 0.0001
            assert abs(balance["shield"] - e["ledger"]["shield"]) < 0.0001
            mapped = Counter()
            for uid, damage in impacts:
                mapped[uid] += damage
            ledger = Counter()
            for h in e["ledger"]["contacts"]:
                if not (h["damage"] or h["absorbed"] or h["evaded"]):
                    continue
                uid = h["uid"]
                ledger[uid] += h["damage"]
                role = ""
                for view in (before, s):
                    if uid in view["enemyIds"]:
                        role = view["enemyNames"][view["enemyIds"].index(uid)]
                        break
                key = (before["room"], h["shot"])
                shot = shots.get(key, "")
                event = next(
                    (
                        v
                        for v in s["events"]
                        if v["kind"] == "health"
                        and v["src"] == uid
                        and v["dst"] == s["playerId"]
                        and v["move"] == h["move"]
                    ),
                    {},
                )
                clip = event.get("clip") or ""
                status = (
                    "confirmed"
                    if key in launches and launches[key]["uid"] == uid
                    else "direct"
                    if not h["shot"] and role
                    else "other"
                )
                inferred = sibling_shot(s, h)
                if inferred and (before["room"], inferred) in launches:
                    key = (before["room"], inferred)
                    shot = shots[key]
                    status = "same_tick_fire"
                    launches[key]["attributed_same_frame"] += h["damage"]
                    launches[key]["same_frame_contacts"] += 1
                if status in ("confirmed", "same_tick_fire"):
                    launch = launches[key]
                    launch["contacts"] += 1
                    launch["hp"] += h["damage"]
                    launch["shield"] += h["absorbed"]
                    launch["dodge"] += int(h["evaded"])
                hits.append(
                    dict(
                        batch=n,
                        i=v["id"],
                        t=count,
                        chapter=before["chapter"],
                        room=before["room"],
                        mode=origin.get(before["room"]),
                        actor=uid,
                        kind=role,
                        clip=clip,
                        shot=h["shot"],
                        same_tick_fire=inferred,
                        name=shot,
                        bind=status,
                        move=h["move"],
                        channel=h["channel"],
                        loss=h["damage"],
                        shield=h["absorbed"],
                        dodge=int(h["evaded"]),
                        decision=d.get("t"),
                        key=e["key"],
                        movement=before["motionClip"],
                        choice=d.get("nav"),
                        defense=d.get("defense"),
                        ready=before["dashReady"],
                    )
                )
            assert all(abs(mapped[k] - ledger[k]) < 0.001 for k in set(mapped) | set(ledger)), (
                n,
                count,
                ledger,
                mapped,
            )
            prior = l
    assert count == v["frames"]
    return list(launches.values()), hits, visits


def dump(path, rows):
    if not rows:
        return
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def run(folder, label, names):
    arc = Archive(folder)
    dest = folder / "reports-normal" / "reviews" / label
    dest.mkdir(exist_ok=False, parents=True)
    journal = []
    for n in names:
        db = arc.read(f"reports-normal/runs/{n}/session.json")
        assert all(
            db[k] for k in ("matched", "isolated", "save_unchanged", "removed", "game_exited")
        )
        for v in db["trials"]:
            entry = dict(
                group=n, index=v["id"], seed=v["seed"], status=v["status"], raw=v["sha256"]
            )
            journal.append(entry)
            if v["status"] == "technical":
                continue
            launches, hits, visits = assess(arc, n, v)
            code = n + "-" + str(v["id"])
            dump(dest / (code + "-volumes.csv"), launches)
            dump(dest / (code + "-receipts.csv"), hits)
            entry["uncovered_debit"] = round(v["loss"] - sum(q["loss"] for q in hits), 5)
            entry["choices"] = visits
            groups = {}
            for z in launches:
                key = z["key"]
                if key in ("Hero_EnergyBall", "SworAura", "LowClassWizard", "HomingPierce"):
                    continue
                g = groups.setdefault(key, Counter())
                g["entities"] += 1
                for k in (
                    "hp",
                    "contacts",
                    "shield",
                    "dodge",
                    "attributed_same_frame",
                    "same_frame_contacts",
                ):
                    g[k] += z[k]
            entry["matched_projectiles"] = groups
            print(
                code,
                entry["uncovered_debit"],
                [(k, r["entities"], r["hp"]) for k, r in groups.items()],
                flush=True,
            )
            with (dest / (code + "-trace.json")).open("x", encoding="utf8") as f:
                json.dump(entry, f, indent=1)
    with (dest / "index.json").open("x", encoding="utf8") as f:
        json.dump(journal, f, indent=1)


if __name__ == "__main__":
    assert __debug__
    run(Path.cwd(), sys.argv[1], sys.argv[2:])
