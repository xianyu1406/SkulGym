"""Reconstruct the large enemy's phases from real isolated and chapter telemetry.
Preserve original results, including the early detector that had no phase model.
"""

from basech import *
from inspectch import sample
from independent_chapter import unpack


def study(name, i):
    task = runs(name)[i]
    meta = dict(
        batch=name,
        id=i,
        seed=task["seed"],
        role=task.get("practice_control") or "offense",
        status=task["status"],
    )
    observed = []
    receipts = []
    active = []
    heights = []
    out = Counter()
    dash = None
    transition = None
    target = None
    pool = None
    phase = 0
    activated = None
    last = None
    count = 0
    frame_at = None
    stages = []
    terminal = None
    rest = None
    warning = None
    tag = set()
    for t, s, d, r in sample(name, i, None):
        subjects = [v for v in entities(s) if v["kind"] == "Yggdrasil"]
        if not subjects:
            continue
        z = subjects[0]
        if target is None:
            target = z["uid"]
            phase = 1
            pool = z["hp"]
            frame_at = t
        assert target == z["uid"]
        if z["hp"] > pool + 0.01:
            if pool <= 1.01 and z["hp"] >= z["maxhp"] - 0.01:
                transition = t
                phase += 1
            else:
                stages.append(dict(t=t, old=pool, new=z["hp"]))
        pool = z["hp"]
        if not s["blocked"] and s["dt"] > 0.016 and activated is None:
            activated = t
        idx = s["enemyIds"].index(target)
        a, b, c, k = s["enemyBoxes"][idx * 4 : idx * 4 + 4]
        if d["t"] == t and (d.get("warning") or d.get("nav", "").startswith("evade")):
            warning = t
        if r["dash"]:
            dash = t
            out["dashes"] += 1
        charge = r["ledger"]
        out["hp_loss"] += charge["damage"]
        out["healing"] += charge["heal"]
        out["absorbed"] += charge["shield"]
        out["phase" + str(phase) + "_loss"] += charge["damage"]
        out["damage"] += sum(v[1] for v in r["hits"] if v[0] == target)
        out["part" + str(phase)] += sum(v[1] for v in r["hits"] if v[0] == target)
        for u, h, move, shot, clip in r["hits"]:
            if u == target:
                out["cast_" + clip] += h
        if target in r["deaths"] and r["state"]["bossKills"] > s["bossKills"]:
            terminal = t + 1
            rest = r["state"]["hp"]
        for ev in charge["contacts"]:
            if ev["damage"] or ev["evaded"] or ev["absorbed"]:
                receipts.append(
                    meta
                    | dict(
                        t=t + 1,
                        phase=phase,
                        channel=ev["channel"],
                        delta=ev["damage"],
                        shield=ev["absorbed"],
                        avoided=int(ev["evaded"]),
                        x=s["footX"],
                        y=s["footY"],
                        box_x=(a + c) / 2,
                        box_y=b,
                        dx=z["dx"],
                        mode=s["motionClip"],
                        ready=s["dashReady"],
                        warning=t - warning if warning is not None else None,
                        dash=t - dash if dash is not None else None,
                        orb_count=len(s["orbs"]),
                        nav=d["nav"],
                    )
                )
                out["evaded"] += int(ev["evaded"])
                out["damaging"] += int(ev["damage"] > 0)
        if t % 4 == 0 or r["dealt"] or r["loss"] or r["dash"]:
            heights.append(
                meta
                | dict(
                    t=t,
                    phase=phase,
                    x=s["footX"],
                    y=s["footY"],
                    life=s["hp"],
                    shield=s["shield"],
                    boss=target,
                    hp=pool,
                    ready=s["dashReady"],
                    key=d["code"],
                    nav=d["nav"],
                    box_left=a,
                    box_right=c,
                    box_low=b,
                    box_top=k,
                    actual=r["key"],
                    out=r["dealt"],
                    loss=r["loss"],
                    dash=r["dash"],
                    shot=len(s["orbs"]),
                )
            )
    raw = batch(name) / task["file"]
    assert sha(raw) == task["sha256"]
    truth = unpack(raw.read_bytes(), task, read(CONF / "chapter.json"))
    if truth["kill"]:
        assert (
            target in truth["death_events"]
            and target in truth["final_zero"]
            and phase == 2
            and transition
            and terminal
            and not stages
        )
    result = meta | dict(
        from_entrance=task["entry"] == "entry",
        reached=bool(target),
        attacker=target,
        first=frame_at,
        active=activated,
        phase2=transition,
        last_hit=terminal,
        hp_at_kill=rest,
        kill=int(truth["kill"]),
        chapter2=truth["chapter_change"],
        control=truth["response"],
        hp_final=task["hp"],
        loss=task["loss"],
        heal=task["heal"],
        raw=task["sha256"],
        **{
            k: out[k]
            for k in (
                "hp_loss",
                "absorbed",
                "phase1_loss",
                "phase2_loss",
                "part1",
                "part2",
                "dashes",
                "evaded",
                "damaging",
                "cast_JumpAttack",
                "cast_AttackA",
                "cast_AttackB",
                "cast_Skill",
            )
        },
    )
    return result, receipts, heights


def batch_study(tag, panels):
    folder = LOG / "boss" / tag
    folder.mkdir(exist_ok=False, parents=True)
    timeline = []
    summary = []
    moves = []
    for n in panels:
        for q in runs(n):
            if q["status"] == "technical":
                continue
            if q["entry"] != "boss" and not any(v["boss"] for v in q["regions"]):
                continue
            row, ec, series = study(n, q["id"])
            summary.append(row)
            moves.extend(ec)
            timeline.extend(series)
    csvout(folder / "boss.csv", summary)
    csvout(folder / "contacts.csv", moves)
    with gzip.open(
        folder / "pose.csv.gz", "wt", encoding="utf-8-sig", newline="", compresslevel=3
    ) as file:
        writer = csv.DictWriter(file, fieldnames=list(timeline[0]))
        writer.writeheader()
        writer.writerows(timeline)
    write(
        folder / "provenance.json",
        dict(
            panels=panels,
            after_the_fact=True,
            spec=read(CONF / "chapter.json")["boss_spec"],
            method=sha(Path(__file__)),
            note="These direct encounters are not counted as whole successes. Boss classifier calibrated after first observed same-ID refill.",
        ),
    )
    print(
        "queried",
        len(summary),
        "kills",
        sum(q["kill"] for q in summary),
        "contacts",
        len(moves),
        "samples",
        len(timeline),
    )


if __name__ == "__main__":
    batch_study(sys.argv[1], sys.argv[2:])
