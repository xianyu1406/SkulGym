"""Standalone time series from complete, signed arena observations.
The display uses scalar game receipts, without video or reconstructed artwork.
"""

from basech import *
from arena_lab import read_zone
from collections import defaultdict, Counter


def extract(n, i, room):
    v = runs(n, False)[i]
    src = batch(n) / v["file"]
    assert v["status"] not in ("active", "technical") and sha(src) == v["sha256"]
    z = next(q for q in v["regions"] if q["room"] == room)
    assert z["kind"] == "mid"
    ids = {}
    labels = defaultdict(set)
    records = []
    rescale_at = 0
    gain = []
    transitions = []
    flags = Counter()
    shot = Counter()
    last = None
    totals = {}
    acc = Counter()
    for t, s, d, e in read_zone(src, z):
        after = e["state"]
        current = entities(s)
        actors = {a["uid"]: a for a in entities(after) if a["maxhp"] > 350 and a["maxhp"] != 3000}
        if not actors and not ids:
            continue
        moves = []
        pick = d.get("slot")
        previous = {q["uid"]: q for q in current}
        for uid, a in actors.items():
            if uid not in ids:
                ids[uid] = len(ids)
            c = ids[uid]
            labels[c].add(a["clip"])
            was = previous.get(uid)
            if was and a["maxhp"] != was["maxhp"]:
                assert (
                    was["hp"] == was["maxhp"]
                    and a["hp"] == a["maxhp"]
                    and not any(x["debit"] for x in totals.values())
                )
                rescale_at = t
            if c not in totals or was and a["maxhp"] != was["maxhp"]:
                totals[c] = dict(
                    cap=a["maxhp"],
                    first=a["hp"],
                    hp=a["hp"],
                    debit=0.0,
                    increase=0.0,
                    pressure=0,
                    kill=None,
                )
            if was and was["maxhp"] == a["maxhp"] and was["hp"] != a["hp"]:
                dx = a["hp"] - was["hp"]
                if dx > 0:
                    totals[c]["increase"] += dx
                if dx < 0:
                    totals[c]["debit"] -= dx
                if dx > max(15, a["maxhp"] * 0.026):
                    moves.append([c, round(dx, 2), a["clip"]])
            totals[c]["hp"] = a["hp"]
        for uid in e.get("deaths", ()):
            if uid not in ids:
                continue
            h = totals[ids[uid]]
            if not h["kill"]:
                h["debit"] += h["hp"]
                h.update(kill=t, hp=0.0)
        for h in e.get("outgoing", ()):
            if h["actor"] in ids and h["origin"] != "unassigned":
                c = ids[h["actor"]]
                acc[c] += h["debit"]
                shot[c, h["tag"]] += h["debit"]
        selected = ids.get(pick, -1)
        if d["t"] == t - 1 and d["task"] == "fight" and selected >= 0:
            if selected != last:
                transitions.append([t - 1, selected])
                last = selected
            flags[d["nav"]] += 1
            totals[selected]["pressure"] += 1
        if moves:
            gain.append([t, moves])
        if moves or e["loss"] or t % 10 == 0 or any(k in ids for k in e.get("deaths", ())):
            records.append(
                [
                    t,
                    round(after["hp"], 2),
                    selected,
                    *[round(totals[j]["hp"], 2) for j in range(len(ids))],
                ]
            )
    assert len(ids) >= 1
    for uid, j in ids.items():
        q = totals[j]
        q["id"] = uid
        q["credited"] = acc[j]
        q["tags"] = {tag: round(damage, 3) for (c, tag), damage in shot.items() if c == j}
        acts = labels[j]
        q["role"] = (
            "出现持续治疗动作"
            if "Teleport_In" in acts and "AttackD" in acts
            else "使用回旋弹"
            if "BigShuriken_Ready" in acts
            else "高位施法"
            if "Attack2(Ready1)" in acts
            else "弓形弹幕"
            if "AttacKB_Loop" in acts
            else "近战与能量攻击"
            if "Explosion_Loop" in acts
            else "敌方单位"
        )
        assert abs(q["first"] + q["increase"] - q["debit"] - q["hp"]) < 0.005
    return dict(
        name=n,
        i=i,
        hash=sha(src),
        seed=v["seed"],
        chapter=z["chapter"],
        room=room,
        from_tick=z["start"],
        duration=z["duration"],
        dealt=z["output"],
        loss=z["loss"],
        heal=z["heal"],
        start_hp=z["entry"]["hp"],
        end_hp=z["last"]["hp"],
        exited=bool(z["exit"] and z != v["regions"][-1]),
        end=v["status"],
        toggles=max(0, len(transitions) - 1),
        foes=list(totals.values()),
        steps=[r for r in records if r[0] >= rescale_at],
        spikes=gain,
    )


if __name__ == "__main__":
    path = LOG / "reviews" / sys.argv[1]
    path.mkdir(parents=True, exist_ok=False)
    entries = []
    for key in sys.argv[2:]:
        n, i, room = key.split("/")
        entries.append(extract(n, int(i), int(room)))
    template = (BASE / "arena_view.html").read_text(encoding="utf8")
    out = path / "index.html"
    out.write_text(
        template.replace("__DATA__", typed(entries).replace("<", "\\u003c")), encoding="utf8"
    )
    seal(path / "actors.json", [{k: v for k, v in q.items() if k != "steps"} for q in entries])
    seal(
        path / "manifest.json",
        manifest(
            [
                out,
                path / "actors.json",
                BASE / "arena_report.py",
                BASE / "arena_view.html",
                BASE / "arena_lab.py",
            ]
        ),
    )
    print(out, len(entries), len(out.read_bytes()))
