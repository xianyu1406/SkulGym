"""Take a second view of real tree phases, including the HP immediately
before rewards. Consecutive contacts and damage are separate measurements."""

from basech import *
from impact_view import revised, Archive
from outledger import adjusted
from inspectch import sample


def tree(n, q):
    meta = dict(batch=n, id=q["id"], seed=q["seed"], eligible=q["full"], kill=q["kill"])
    frames = []
    direct = []
    measure = Counter()
    killed = None
    first_hp = None
    end = q["boss_count_event"] or q["frames"]
    first = q["boss_first"]
    phase2 = q["phases"].get("1")
    uid = None
    latest = None
    change = None
    for t, s, d, r in sample(n, q["id"], None):
        if t < first:
            continue
        if t >= end:
            break
        after = r["state"]
        if first_hp is None:
            first_hp = s["hp"]
        enemies = [c for c in entities(s) if c["kind"] == "Yggdrasil"]
        if not enemies:
            continue
        q0 = enemies[0]
        if not uid:
            uid = q0["uid"]
        assert q0["uid"] == uid
        phase = 1 if phase2 is None or t < phase2 else 2
        hits, deaths, issues = adjusted(s, after)
        dmg = sum(item[1] for item in hits if item[0] == uid)
        measure[f"part{phase}"] += dmg
        act = r["ledger"]
        measure[f"loss{phase}"] += act["damage"]
        measure["shield"] += act["shield"]
        measure["heal"] += act["heal"]
        if r["dash"]:
            measure["dash"] += 1
        if uid in deaths:
            killed = t + 1
            change = after["bossKills"] - s["bossKills"]
        for v in act["contacts"]:
            if not (v["evaded"] or v["damage"] or v["absorbed"]):
                continue
            measure["confirmed_evade"] += int(v["evaded"])
            direct.append(
                meta
                | dict(
                    phase=phase,
                    at=t + 1,
                    source=v["uid"],
                    loss=v["damage"],
                    shield=v["absorbed"],
                    evade=v["evaded"],
                    channel=v["channel"],
                    action=d.get("nav"),
                    prior=s["motionClip"],
                    ready=s["dashReady"],
                    held=after["held"],
                )
            )
        latest = after["hp"]
        j = s["enemyIds"].index(uid)
        x0, y0, x1, y1 = s["enemyBoxes"][j * 4 : j * 4 + 4]
        if dmg or act["damage"] or r["dash"] or t == d["t"]:
            frames.append(
                meta
                | dict(
                    t=t + 1,
                    phase=phase,
                    uid=uid,
                    x=s["footX"],
                    y=s["footY"],
                    hp_before=s["hp"],
                    hp_after=after["hp"],
                    enemy_before=q0["hp"],
                    to_enemy=dmg,
                    loss=act["damage"],
                    absorbed=act["shield"],
                    healed=act["heal"],
                    lo_x=x0,
                    hi_x=x1,
                    lo_y=y0,
                    hi_y=y1,
                    inferred=d["nav"],
                    action=r["key"],
                    dash=r["dash"],
                    orbs=len(s["orbs"]),
                )
            )
    if q["kill"]:
        assert killed == end and change > 0
        assert (
            abs(first_hp + measure["heal"] - sum(measure["loss" + str(k)] for k in (1, 2)) - latest)
            < 0.001
        )
    assert abs(measure["part1"] + measure["part2"] - q["damage_to_boss"]) < 0.001
    return (
        meta
        | dict(
            entity=uid,
            first=first,
            phase2=phase2,
            death=killed,
            counter_increment=change,
            after=q["response"],
            entered=first_hp,
            end_of_fight=latest,
            last_hp=q["hp"],
            after_fight_change=q["hp"] - latest,
            part1=measure["part1"],
            part2=measure["part2"],
            loss1=measure["loss1"],
            loss2=measure["loss2"],
            heal=measure["heal"],
            absorbed=measure["shield"],
            dash=measure["dash"],
            confirmed_evades=measure["confirmed_evade"],
        ),
        direct,
        frames,
    )


def run(tag, names):
    result = LOG / "boss" / tag
    result.mkdir(exist_ok=False, parents=True)
    games = []
    events = []
    frames = []
    if not names:
        names = [
            p.stem
            for p in sorted(ORDER.glob("*.json"))
            if read(p)["kind"] in ("chapter-eval", "chapter-dev")
        ]
    arc = Archive(ROOT)
    for n in names:
        q = read(lockfile(n))
        if q["entry"] != "entry":
            raise ValueError("whole chapters only")
        assertions = revised(arc, n)
        assert len(runs(n)) == len(q["plan"]) == len(assertions)
        for s in assertions:
            if not s["boss"]:
                continue
            path = LOG / "outgoing" / n / "corrections.json"
            assert path.is_file()
            trial, records, stream1 = tree(n, s)
            print(
                n,
                s["id"],
                trial["kill"],
                trial["entered"],
                trial["end_of_fight"],
                trial["last_hp"],
                flush=True,
            )
            games.append(trial)
            events.extend(records)
            frames.extend(stream1)
    csvout(result / "encounters.csv", games)
    if events:
        csvout(result / "contacts.csv", events)
    with gzip.open(result / "poses.csv.gz", "wt", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(frames[0]))
        w.writeheader()
        w.writerows(frames)
    seal(
        result / "inputs.json",
        dict(
            names=names,
            versions=manifest(
                [Path(__file__), BASE / "outledger.py"] + [lockfile(n) for n in names]
            ),
        ),
    )


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:])
