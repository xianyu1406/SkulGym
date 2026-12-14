"""Read-only provenance, coverage, case selection and disjoint strata."""

import csv
from collections import Counter, defaultdict

from data import OUT, PLANS, digest, events, load, read, write
from eval_combat import reduce
from keys import wire

SESSIONS = (
    "turn",
    "scout",
    "scout2",
    "fit",
    "natural",
    "extra",
    "held",
    "loose",
    "blind",
    "challenge",
    "boundary",
    "late",
)
SCORED = ("fit", "extra", "natural", "held", "loose", "blind")


def dataset():
    return [t for label in SCORED for t in load(label) if t.split != "scout"]


def audit(ts, rows, out):
    sessions = {}
    with (out / "index.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(
            ["path", "split", "group", "case", "rep", "seed", "map", "length", "status", "sha256"]
        )
        for label in SESSIONS:
            m = read(OUT / label / "session.json")
            fields = ("removed", "matched", "isolated", "game_exited", "save_unchanged")
            assert all(m[k] for k in fields)
            plan = PLANS / (label + ".json")
            assert digest(plan) == m["plan_sha"]
            sessions[label] = {k: v for k, v in m.items() if k != "trials"} | {
                "n": len(m["trials"])
            }
            for c, t in zip(read(plan), m["trials"], strict=True):
                p = OUT / label / t["file"]
                assert digest(p) == t["sha256"]
                w.writerow(
                    [
                        label + "/" + t["file"],
                        t["split"],
                        c.get("group", "probe"),
                        t["name"],
                        t["rep"],
                        t["seed"],
                        t["map"],
                        t["n"],
                        t["status"],
                        t["sha256"],
                    ]
                )
    write(out / "sessions.json", sessions)
    count = Counter()
    missing = Counter()
    damage = defaultdict(Counter)
    contacts = []
    issues = []
    repetitions = defaultdict(list)
    hits = []
    key_by_file = {t.key: t for t in ts}
    for t in ts:
        prev = t.states[0]
        counters = Counter()
        last_dash = None
        ended = None
        was_hit = None
        last_shot = {}
        for i, s in enumerate(t.states[1:], 1):
            count["ticks"] += 1
            for k in (
                "x",
                "y",
                "vx",
                "vy",
                "footX",
                "footY",
                "facing",
                "desired",
                "hp",
                "shield",
                "skill1Cd",
                "skill2Cd",
                "motion",
                "motionClip",
                "actionType",
                "motionTime",
                "held",
                "pressed",
                "released",
                "actorDt",
                "dt",
                "invulnerability",
                "evasion",
                "events",
                "orbs",
            ):
                if s.get(k) in (None, "") or (k == "motionTime" and not s["hasMotion"]):
                    missing[k] += 1
            count["enemy_slots"] += len(s["enemyIds"])
            count["unique_ids"] += int(len(set(s["enemyIds"])) == len(s["enemyIds"]))
            count["enemy_box_available"] += sum(
                s["enemyBoxes"][j + 2] > s["enemyBoxes"][j]
                for j in range(0, len(s["enemyBoxes"]), 4)
            )
            count["orb_frames"] += len(s["orbs"])
            count["orb_boxes"] += sum(o["w"] > 0 and o["h"] > 0 for o in s["orbs"])
            if (
                s["held"] != wire(t.actions[i - 1])
                or (s["held"] & ~prev["held"]) != s["pressed"]
                or (prev["held"] & ~s["held"]) != s["released"]
            ):
                counters["input_edge"] += 1
            if (
                s["unityFrame"] != prev["unityFrame"] + 1
                or s["frame"] != prev["frame"] + 1
                or s["bindFrame"] + 1 != s["unityFrame"]
            ):
                counters["gap"] += 1
            if s["blocked"]:
                counters["input_lock"] += 1
            if s["dt"] < 0.0166:
                counters["world_slow"] += 1
            if s["actorDt"] < 0.0166:
                counters["actor_slow"] += 1
            if s["actorDt"] == 0:
                counters["actor_stop"] += 1
            if s["room"] != prev["room"]:
                counters["room"] += 1
            if s["wallLeft"] or s["wallRight"]:
                counters["wall"] += 1
            if s["items"] or any(s["traits"]) or s["skull"] != "Skul":
                counters["loadout"] += 1
            for e in events(s):
                count["event_" + e["kind"]] += 1
                if e["kind"] == "cast" and e["src"] == t.player:
                    count["player_cast"] += 1
                    count["player_box"] += int(e["hasBox"])
                if e["src"] == t.player and e["kind"] == "start":
                    if e["tag"] == "Dash":
                        ended = (
                            "chain" if last_dash is not None and i - last_dash <= 24 else "single"
                        )
                        last_dash = i
                    if e["tag"] == "Jump" and last_dash is not None and i - last_dash < 24:
                        ended = "jump_cancel"
                if e["kind"] == "fire":
                    last_shot[e["shot"]] = i
                if e["kind"] != "health":
                    continue
                if e["key"] == "Projectile":
                    count["projectile_health"] += 1
                    count["projectile_linked"] += int(e["shot"] in last_shot)
                if e["src"] == t.player:
                    key = e["clip"] or e["key"]
                    damage[key][str(e["amount"])] += 1
                    count["outgoing"] += 1
                    count["crit_eligible"] += int(e["canCrit"])
                    count["crit"] += int(e["crit"])
                    hits.append(
                        [
                            t.key,
                            i,
                            e["src"],
                            e["dst"],
                            e["move"],
                            e["shot"],
                            key,
                            e["baseValue"],
                            e["amount"],
                            e["crit"],
                            e["canCrit"],
                            e["hp"],
                            e["shield"],
                        ]
                    )
                if e["dst"] == t.player:
                    age = (i - last_dash + 1) if last_dash is not None else None
                    reason = (
                        "damage"
                        if e["amount"] > 0
                        else "evade"
                        if s["evasion"]
                        else "invulnerable"
                        if s["invulnerability"]
                        else "unknown"
                    )
                    contacts.append(
                        dict(
                            file=t.key,
                            tick=i,
                            kind=e["key"],
                            amount=e["amount"],
                            attacker=e["src"],
                            shot=e["shot"],
                            since_hit=i - was_hit if was_hit else None,
                            dash_age=age,
                            context=ended,
                            result=reason,
                        )
                    )
                    if e["amount"] > 0:
                        was_hit = i
            prev = s
        if counters:
            issues.append(dict(file=t.key, flags=dict(counters)))
        repetitions[t.case["name"]].append(
            [
                t.key,
                t.states[-1]["damage"],
                t.states[-1]["taken"],
                [j for j, e in t.taken() if e["amount"]],
            ]
        )
    with (out / "damage.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(
            ["file", "tick", "source", "target", "instance", "shot", "action", "base", "damage", "critical", "eligible", "remaining_hp", "shield"]
        )
        w.writerows(hits)
    write(out / "contacts.json", contacts)
    write(
        out / "audit.json",
        dict(
            counts=dict(count),
            missing=dict(missing),
            damage={k: dict(v) for k, v in damage.items()},
            issues=issues,
            repetitions={k: v for k, v in repetitions.items() if len(v) > 1},
            frozen=read(OUT / "freeze.json")["frozen"],
        ),
    )
    write(
        out / "divergences.json",
        [
            {
                "file": r["file"],
                "profile": r["profile"],
                "split": r["split"],
                "first": r["first"],
                "unmatched": {
                    k: {"miss": v["missing"], "false": v["extra"]}
                    for k, v in r["score"].items()
                    if v["fn"] or v["fp"]
                },
            }
            for r in rows
            if r["first"] or any(s["fn"] or s["fp"] for s in r["score"].values())
        ],
    )
    boundaries = {}
    for kind in ("Melee", "Projectile"):
        for age in range(12, 16):
            entries = [e for e in contacts if e["dash_age"] == age and e["kind"] == kind]
            boundaries[f"{kind}_{age}"] = dict(Counter(e["result"] for e in entries)) | {
                "n": len(entries)
            }
    boundaries["contexts"] = {
        kind: dict(
            Counter(e["result"] for e in contacts if e["context"] == kind and e["dash_age"] <= 24)
        )
        for kind in ("single", "chain", "jump_cancel")
    }
    write(out / "boundaries.json", boundaries)
    by_type = {}
    for split in ("fit", "holdout", "blind"):
        chosen = [r for r in rows if r["split"] == split and r["profile"] != "targets"]
        groups = defaultdict(list)
        for r in chosen:
            t = key_by_file[r["file"]]
            keys = t.actions
            if any(wire(a) & 64 for a in keys):
                first = next(i for i, a in enumerate(keys) if wire(a) & 64)
                groups["ground_press" if t.states[first]["grounded"] else "air_press"].append(r)
            if any(wire(a) & 128 for a in keys):
                groups["skill1"].append(r)
            if any(wire(a) & 256 for a in keys):
                groups["skill2"].append(r)
            if t.group == "transition":
                groups["handoff"].append(r)
            if t.group in ("dodge", "arrow_dodge", "arrow_chain"):
                groups[t.group].append(r)
            if r["profile"] in ("ent", "archer"):
                groups["natural"].append(r)
        by_type[split] = {key: reduce(v) for key, v in groups.items()}
    write(out / "by_type.json", by_type)
    return count
