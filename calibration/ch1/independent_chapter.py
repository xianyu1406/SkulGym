"""Stand-alone chapter evidence reader. No imports from the game controller."""

import argparse, json, csv, sys, gzip, io, hashlib, random
from pathlib import Path
from collections import Counter, defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive, health, button, objects, check_close, digest


def active(s):
    return bool(
        s.get("playerId")
        and s["hp"] > 0
        and s["map"]
        and s.get("chapter")
        and s["room"] > 0
        and s.get("skull") == "Skul"
    )


def playable(s):
    return bool(active(s) and not s.get("dialogue") and not s["blocked"] and s["dt"] > 0.016)


def resources(s):
    return {
        k: s.get(k)
        for k in (
            "playerId",
            "hp",
            "maxHp",
            "shield",
            "gold",
            "items",
            "essence",
            "bones",
            "quartz",
            "revives",
            "skull",
        )
    }


def outgoing(before, after):
    # Not a hit unless target identity and positive health decrease are both present.
    beginning = defaultdict(list)
    actual = []
    finish = set()
    for e in after["events"]:
        if e["kind"] == "death" and e["dead"]:
            finish.add(e["src"])
        if e["src"] != before["playerId"]:
            continue
        key = e["dst"], e["move"], e["shot"]
        if e["kind"] == "prehp":
            beginning[key].append(e["hp"])
        if e["kind"] == "health" and beginning[key]:
            h = beginning[key].pop(0)
            if h > e["hp"] and e["amount"] > 0:
                actual.append((e["dst"], h - e["hp"], e["hp"]))
    return actual, finish


def roomlabel(s):
    return s["chapter"], s["room"], s["map"]


def unpack(raw, ticket, config):
    phase = ticket["panel"]
    practice = phase == "boss-dev"
    rawentry = not practice and ticket.get("entry") == "entry"
    lookup = config.get("boss_spec", {})
    bosses = set(config.get("boss", []))
    mids = set(config.get("mid", []))
    tiers = [set(v) for v in lookup.get("phases", [])]
    groups = defaultdict(set)
    first_seen = {}
    issued = {}
    prev = None
    cmd = None
    stats = Counter()
    visits = []
    room = None
    actions = []
    damages = []
    transactions = []
    gates = []
    flags = []
    door = None
    chapter2 = None
    response = None
    last_at = 0
    frames = 0
    next_room = False
    arrival = None
    death = False
    last_buy = -10000
    grave = None
    key_change = None
    initial = None
    mid = False
    mid_damage = 0
    mid_done = False
    visited_mid = set()
    start_boss = None
    end_boss = None
    boss_targets = set()
    boss_hollow = set()
    defeated = set()
    received = 0.0
    gain = 0.0
    drops = 0
    skill_changes = []
    boss_clock = None
    reset_actor = None
    phase_reset = None
    phase_health = {}
    double_life = lookup.get("shared_refill", False)
    reached_phases = {}
    phase_hurt = Counter()
    bcount = None
    interrupted = False
    step = 0
    ready = None

    def flag(t, why):
        if len(flags) < 80:
            flags.append((t, why))

    def enter(s, t):
        nonlocal room
        room = {
            "chapter": s["chapter"],
            "map": s["map"],
            "room": s["room"],
            "start": t,
            "start_hp": s["hp"],
            "stage": s["stage"],
            "path": s["path"],
            "gold": s["gold"],
            "entry_items": s["items"],
            "active": False,
            "hits": 0.0,
            "killed": 0,
            "cleared": None,
            "took": 0.0,
            "healed": 0.0,
            "shield": 0.0,
            "overflow": 0.0,
            "end_hp": s["hp"],
            "end": t,
            "confirmed": False,
            "final_gold": s["gold"],
            "final_items": s["items"],
            "visible": set(),
            "last_input": None,
            "seen_types": set(),
            "mid": False,
            "boss": False,
            "shop": False,
            "arrival": None,
        }
        visits.append(room)

    def see(s, t):
        nonlocal mid, mid_done, start_boss, bcount, chapter2, ready, reset_actor, phase_reset
        if not active(s):
            return
        if s["chapter"] == "Chapter2":
            if chapter2 is None and room["chapter"] == "Chapter2":
                chapter2 = t
            return
        if s["chapter"] != "Chapter1":
            flag(t, "unexpected chapter")
        if ready is None and playable(s):
            ready = t
        if room is None or (room["chapter"], room["room"], room["map"]) != roomlabel(s):
            return
        room["end"] = t
        room["end_hp"] = s["hp"]
        room["final_gold"] = s["gold"]
        room["final_items"] = s["items"]
        if s["cleared"] and s["enemyCount"] == 0 and room["cleared"] is None:
            room["cleared"] = t
        for name in s.get("objectNames", []):
            typ = name.split("/")[0]
            room["visible"].add(typ)
            if typ in ("AbilityBuffDisplay", "CollectorReroll") or any(
                z in typ.lower() for z in ("shop", "merchant", "restaur", "blackmarket", "peddler")
            ):
                room["shop"] = True
        for k, (uid, name) in enumerate(zip(s["enemyIds"], s["enemyNames"], strict=True)):
            ref = (s["room"], uid)
            if ref in first_seen and first_seen[ref] != name:
                flag(t, "entity identity")
            first_seen[ref] = name
            room["seen_types"].add(name)
            if name != "Unspecified" or 1 <= s["enemies"][13 * k + 5] < 2999:
                room["active"] = True
            if name in mids or (
                config.get("identify_mid")
                and name == "Unspecified"
                and not s["cleared"]
                and 350 < s["enemies"][13 * k + 5] < 2800
            ):
                mid = True
                room["mid"] = True
                visited_mid.add(uid)
            if name in bosses:
                room["boss"] = True
                if start_boss is None:
                    start_boss = t
                    bcount = s["bossKills"]
                boss_targets.add(uid)
                if double_life:
                    life = s["enemies"][13 * k + 4]
                    maximum = s["enemies"][13 * k + 5]
                    if (
                        0 < phase_health.get(uid, maximum) <= 1.001
                        and life >= maximum - 0.01
                        and life > 1
                        and phase_hurt[0] > 0
                    ):
                        if phase_reset is not None:
                            flag(t, "extra boss phase")
                        reset_actor = uid
                        phase_reset = t
                        reached_phases[1] = t
                    phase_health[uid] = life
                    reached_phases.setdefault(0, t)
            for ix, names in enumerate(tiers):
                if not double_life and name in names:
                    reached_phases.setdefault(ix, t)

    for row in map(json.loads, gzip.GzipFile(fileobj=io.BytesIO(raw))):
        tag = row["kind"]
        if tag == "spawn":
            assert prev is None
            initial = prev = row["state"]
            assert initial["seed"] == ticket["seed"]
            if not active(initial) or initial["chapter"] != "Chapter1" or initial["frame"] != 0:
                flag(0, "incomplete opening")
            if (
                not practice
                and (
                    initial["stage"],
                    initial["path"],
                    initial["node"],
                    initial["room"],
                )
                not in ((0, 0, 0, 1), (0, 0, 1, 1))
                or (not practice and initial["map"].split("(")[0] != "Entry")
            ):
                flag(0, "not chapter entry")
            if (
                initial["hp"] != 100
                or initial["maxHp"] != 100
                or initial["items"]
                or initial["skull"] != "Skul"
                or initial["difficulty"] != -1
                or initial["rookie"]
                or any(initial["traits"])
                or any(
                    initial.get(k)
                    for k in (
                        "damage",
                        "taken",
                        "bossKills",
                        "revives",
                        "gold",
                        "shield",
                        "nextSkull",
                    )
                )
            ):
                flag(0, "opening constraints")
            enter(prev, 0)
            see(prev, 0)
            continue
        if tag == "decision":
            assert row["t"] == frames
            cmd = row
            stats["choices"] += 1
            step = 0
            continue
        if tag == "error":
            interrupted = True
            continue
        assert tag == "frame" and prev and cmd
        frames += 1
        step += 1
        s = row["state"]
        q = row["key"]
        wire = button(q)
        if response is not None:
            flag(frames, "continued after chapter response")
        if step == 1 and q != cmd["code"]:
            flag(frames, "unmatched decision")
        if step > 1:
            ref = cmd["code"]
            follow = ref % 3 if ref < 6 or 9 <= ref <= 11 else 97 if ref in (96, 97) else 0
            if step > 4 or q != follow:
                flag(frames, "held command")
        if s["frame"] != frames or s["unityFrame"] != prev["unityFrame"] + 1:
            flag(frames, "dropped observation")
        if (
            s["rookie"]
            or s["difficulty"] != -1
            or any(s["traits"])
            or s["revives"]
            or s.get("nextSkull")
            or s["skull"] not in ("Skul", "", None)
        ):
            flag(frames, "character or difficulty")
        if wire & 512 or wire & 3 == 3 or wire & 12 == 12:
            flag(frames, "invalid combination")
        if (
            playable(prev)
            and playable(s)
            and roomlabel(prev) == roomlabel(s)
            and not row.get("transition")
            and s["held"] != wire
        ):
            flag(frames, "missing receipt")
        if initial["playerId"] != s["playerId"]:
            flag(frames, "player identity")
        if s["playerId"] == prev["playerId"]:
            b, _, hits, kills = health(prev, s)
            check_close(b["loss"], row["loss"])
            check_close(b["heal"], row["heal"])
            stats.update(b)
            if b["unresolved"] > 1e-5:
                flag(frames, "debit mismatch")
            room["took"] += b["loss"]
            room["healed"] += b["heal"]
            room["shield"] += b["shield"]
            room["overflow"] += b["overflow"]
            if b["loss"]:
                damages.append((frames, b["loss"], room["room"]))
            if s.get("maxHp") != prev.get("maxHp"):
                stats["cap_plus"] += b["heal"] if s["maxHp"] > prev["maxHp"] else 0
            if (
                s["gold"] != prev["gold"]
                or s["items"] != prev["items"]
                or s["essence"] != prev["essence"]
                or b["heal"]
            ):
                transactions.append(
                    dict(
                        t=frames,
                        room=room["room"],
                        pre=resources(prev),
                        after=resources(s),
                        recent=(frames - last_buy) <= 180,
                    )
                )
            if (
                s["gold"] < prev["gold"]
                and frames - last_buy > 240
                and not (wire in (2048, 4096) and s["held"] == wire)
            ):
                flag(frames, "unexplained currency decrease")
            if s["items"] != prev["items"] and frames - last_buy > 240:
                flag(frames, "unexplained inventory transfer")
            dmg, confirmed = outgoing(prev, s)
            for uid, amount, remaining in dmg:
                name = first_seen.get((prev["room"], uid))
                if name:
                    room["hits"] += amount
                if uid in visited_mid:
                    mid_damage += amount
                if uid in boss_targets:
                    received += amount
                    if remaining == 0:
                        boss_hollow.add(uid)
                    for ix, names in enumerate(tiers):
                        if name in names and (
                            not double_life or ix == int(phase_reset is not None)
                        ):
                            phase_hurt[ix] += amount
            defeated.update(confirmed & boss_targets)
            room["killed"] += len(kills)
        if s["outcome"] == "death" or s["playerId"] == initial["playerId"] and s["hp"] <= 0:
            death = True
        if door is not None and prev["bones"] != s["bones"]:
            door["bone_ticks"].append((frames, prev["bones"], s["bones"], bool(s["blocked"]), wire))
        if (
            wire == 2048
            and s["held"] == wire
            and any(k.split("/")[0] == "Grave" and popup for k, popup, _ in objects(prev))
        ):
            grave = prev["room"]
        if wire in (2048, 4096):
            actions.append((frames, cmd["task"], wire, s["held"]))
            last_buy = frames
        if (
            wire == 2048
            and s["held"] == wire
            and any(
                prompt
                and (
                    gate
                    or (
                        name.startswith("BossGate/")
                        or name.startswith("InteractionInvoker/")
                        and any(key.startswith("BossGate/") for key, _, _ in objects(prev))
                    )
                    and end_boss is not None
                    and room["boss"]
                    and prev["cleared"]
                )
                for name, prompt, gate in objects(prev)
            )
        ):
            door = dict(
                frame=frames - 1,
                start=prev["room"],
                before=resources(prev),
                confirmed=bool(prev["cleared"] and room["cleared"] is not None),
                typ="exit",
                valid_prompt=True,
                skipped_grave=bool(
                    grave == prev["room"]
                    and any(k.startswith("DroppedGear/") for k in prev["objectNames"])
                ),
                bone_ticks=[],
            )
            room["last_input"] = frames - 1
        if active(s) and s["room"] != room["room"]:
            if s["room"] <= room["room"] and s["chapter"] == room["chapter"]:
                flag(frames, "returned to previous progression state")
            if s["chapter"] == room["chapter"] and s["room"] > room["room"] + 1:
                flag(frames, "missing chamber")
            if room["mid"] and room["hits"] > 0 and room["cleared"] is not None:
                mid_done = True
            valid = bool(door and door["start"] == room["room"])
            proof = (
                door
                or dict(
                    frame=None,
                    start=room["room"],
                    before=room["last"] if "last" in room else None,
                    typ="unexplained",
                    confirmed=False,
                    valid_prompt=False,
                )
            ) | dict(after=resources(s), entry=frames, to=s["room"], target=s["map"])
            if not valid:
                flag(frames, "no verified progression trigger")
            elif proof["before"] != proof["after"]:
                # Preserve every change. A skipped grave can be followed by
                # positive bone receipts during the input-locked transition.
                diff = {k for k, u in proof["before"].items() if proof["after"][k] != u}
                ticks = proof["bone_ticks"]
                explained = (
                    diff == {"bones"}
                    and proof["skipped_grave"]
                    and ticks
                    and all(
                        post > prior and blocked and sent == 0
                        for _, prior, post, blocked, sent in ticks
                    )
                    and sum(row[2] - row[1] for row in ticks)
                    == proof["after"]["bones"] - proof["before"]["bones"]
                )
                if explained:
                    proof["explanation"] = (
                        "positive bone receipts after skipped grave, during blocked transition"
                    )
                else:
                    flag(frames, "resource discontinuity")
            if room["active"] and not proof["confirmed"]:
                flag(frames, "combat wave unresolved")
            gates.append(proof)
            room["confirmed"] = valid
            room["arrival"] = frames
            door = None
            enter(s, frames)
        see(s, frames)
        if start_boss is not None and s["bossKills"] > bcount and not end_boss:
            end_boss = frames
        if chapter2 is not None and active(prev) and prev["chapter"] == "Chapter2":
            d = wire & 3
            if wire not in (0, 1, 2):
                flag(frames, "non-probe action in next chapter")
            if (
                playable(s)
                and playable(prev)
                and s["chapter"] == "Chapter2"
                and d
                and s["held"] == wire
                and (s["footX"] - prev["footX"]) * (1 if d == 2 else -1) > 0.025
            ):
                response = frames
        prev = s
    if not interrupted:
        assert frames == ticket["frames"]
    for v in visits:
        v["visible"] = sorted(v["visible"])
        v["seen_types"] = sorted(v["seen_types"])
    stages = (
        len(tiers) >= 2
        and len(reached_phases) == len(tiers)
        and all(reached_phases[a] < reached_phases[a + 1] for a in range(len(tiers) - 1))
        and all(phase_hurt[a] > 0 for a in range(len(tiers)))
    )
    final_identity = (
        any(
            first_seen.get((r["room"], v)) in tiers[-1]
            for r in visits
            for v in (defeated | boss_hollow)
        )
        if tiers
        else False
    )
    terminal = bool(
        start_boss is not None
        and end_boss is not None
        and end_boss > start_boss
        and received > 0
        and stages
        and final_identity
        and (
            not double_life
            or (
                reset_actor is not None
                and reset_actor in defeated
                and reset_actor in boss_hollow
                and end_boss > phase_reset
            )
        )
    )
    if chapter2 is not None and (not end_boss or chapter2 <= end_boss):
        flag(frames, "unverified end sequence")
    if abs(100 - stats["loss"] + stats["heal"] - prev["hp"]) > 1.0e-4:
        flag(frames, "resource sum")
    complete = bool(
        not flags
        and rawentry
        and not death
        and not interrupted
        and terminal
        and mid
        and mid_done
        and mid_damage
        and response
        and response == frames
        and prev["hp"] > 0
        and ticket["status"] == "second_control"
    )
    route = [a["map"] for a in visits if a["chapter"] == "Chapter1"]
    return dict(
        seed=ticket["seed"],
        id=ticket["id"],
        arm=ticket["arm"],
        status=ticket["status"],
        entry=rawentry,
        practice=practice,
        full=complete,
        frames=frames,
        hp=prev["hp"],
        loss=stats["loss"],
        heal=stats["heal"],
        shield=stats["shield"],
        overkill=stats["overflow"],
        unresolved=stats["unresolved"],
        cap_gain=stats["cap_plus"],
        mid=mid,
        mid_clear=mid_done,
        mid_damage=mid_damage,
        boss=start_boss is not None,
        kill=terminal,
        boss_first=start_boss,
        boss_count_event=end_boss,
        damage_to_boss=received,
        phases=reached_phases,
        phase_damage=dict(phase_hurt),
        final_zero=sorted(boss_hollow),
        death_events=sorted(defeated),
        first_control=ready,
        chapter_change=chapter2,
        response=response,
        route=route,
        rooms=visits,
        gateproof=gates,
        actions=actions,
        injuries=damages,
        transactions=transactions,
        issues=flags,
        dead=death,
    )


def registration(arc, n, q):
    prefix = "reports-ch1/"
    base = prefix + "versions/" + n + "/"
    for component, h in q["policy_sources"].items():
        assert h == arc.hash(base + "calibration/ch1/" + component + ".py")
    for weight, h in q["networks"].items():
        assert h == arc.hash(base + "configs/ch1/" + weight)
    ref = q["prior_gate"]
    assert arc.hash(prefix + "registration/" + ref + ".json") == q["gate_hash"]
    assert arc.read(prefix + "results/" + ref + "/gate.json")["passed"]
    allocation = q["allocation"]
    stream = random.Random(q["seed"])
    assert json.loads(json.dumps(stream.getstate())) == allocation["initial"]
    used = set(allocation["prior"])
    ok = []
    repeated = []
    for draw in allocation["all_draws"]:
        assert draw == stream.randrange(10_000_000, 1_999_999_999)
        if draw in used or draw in ok:
            repeated.append(draw)
        else:
            ok.append(draw)
    assert repeated == allocation["repeated"]
    if q.get("development_recheck"):
        assert q["kind"] == "chapter-dev" and q["entry"] == "entry"
        prev = q["development_recheck"]
        earlier = arc.read(prefix + "registration/" + prev + ".json")
        assert earlier["kind"] in ("chapter-dev", "chapter-eval") and earlier["time"] < q["time"]
        if earlier["kind"] == "chapter-eval":
            meta = arc.read(prefix + "results/" + prev + "/chapter-proof.json")
            assert meta["total"] == len(q["plan"]) == 10 and not meta["passed"]
            assert meta["registry"] == arc.hash(prefix + "registration/" + prev + ".json")
            assert arc.read(prefix + "runs/" + prev + "/session.json")["finished"] < q["time"]
        assert [v["seed"] for v in earlier["plan"]] == [v["seed"] for v in q["plan"]]
        assert set(ok).isdisjoint(allocation["prior"])
        assert all(v["seed"] in used for v in q["plan"])
    else:
        assert ok == [v["seed"] for v in q["plan"]]
    assert json.loads(json.dumps(stream.getstate())) == q["rng_after"]
    if q["kind"] == "chapter-eval":
        first = q["first_run"]
        last = arc.read(prefix + "registration/" + first + ".json")
        assert last["kind"] == "chapter-dev" and last["time"] < q["time"]
        assert last["entry"] == q["entry"] == "entry"
        assert (
            last["arm"] == q["arm"]
            and last["policy_sources"] == q["policy_sources"]
            and last["networks"] == q["networks"]
        )
        assert {k: v for k, v in last["config"].items() if k != "budgets"} == {
            k: v for k, v in q["config"].items() if k != "budgets"
        }

        def config_fingerprints(meta):
            prefix1 = "reports-ch1/versions/" + meta["name"] + "/configs/ch1/"
            return {
                k[len(prefix1) :]: v
                for k, v in meta["files"].items()
                if k.startswith(prefix1) and k[len(prefix1) :] != "chapter.json"
            }

        assert config_fingerprints(q) == config_fingerprints(last)
        evidence = q["validation"]
        result = prefix + "results/" + first + "/"
        assert arc.hash(result + "chapter-proof.json") == evidence["verdict"]
        v = arc.read(result + "steps.json")[evidence["id"]]
        assert v["full"] and v["frames"] == evidence["measured"]["total"]
        assert last["signature"] == evidence["sealed"]
        assert all(v["entry"] == "entry" and v["diagnostic_stop"] == "" for v in q["plan"])
        assert len(ok) == 10


def inspect(arc, n):
    base = "reports-ch1/"
    lock = base + "registration/" + n + ".json"
    q = arc.read(lock)
    registration(arc, n, q)
    assert q["kind"] in ("chapter-dev", "boss-dev", "chapter-eval")
    place = base + "runs/" + n + "/"
    db = arc.read(place + "session.json")
    assert (
        db["lock"] == arc.hash(lock)
        and db["entry"] == q["entry"]
        and db["version"] == "v1.09.02.3a3"
    )
    assert not q["skip_story"] and db["build"] == "20492693"
    assert all(db[k] for k in ("matched", "isolated", "save_unchanged", "removed", "game_exited"))
    for k, h in q["files"].items():
        assert arc.hash(k) == h
    trials = []
    for idx, (t, p) in enumerate(zip(db["trials"], q["plan"], strict=True)):
        assert t["id"] == idx and all(t[k] == v for k, v in p.items())
        if t.get("sha256"):
            raw = arc.raw(place + t["file"])
            assert digest(raw) == t["sha256"]
        if t["status"] in ("technical", "map_mismatch"):
            r = dict(
                id=idx,
                seed=t["seed"],
                arm=t["arm"],
                full=False,
                boss=False,
                kill=False,
                dead=False,
                status=t["status"],
                error=t.get("error", "interruption"),
                frames=t.get("frames", 0),
                issues=["technical"],
            )
        else:
            r = unpack(raw, t, q["config"])
        trials.append(r)
    assert len(q["plan"]) == len(trials) == len(set(t["seed"] for t in trials))
    winners = [t for t in trials if t["full"]]
    paths = {tuple(t["route"]) for t in winners}
    verdict = dict(
        name=n,
        registry=db["lock"],
        version=q["kind"],
        total=len(trials),
        boss=sum(int(r["boss"]) for r in trials),
        kill=sum(int(r["kill"]) for r in trials),
        dead=sum(int(r["dead"]) for r in trials),
        full=len(winners),
        unique=len(paths),
        passed=False,
    )
    if q["kind"] == "chapter-eval":
        assert q["entry"] == "entry" and len(trials) == 10
        assert q["prior_gate"] and q["first_run"]
        verdict["passed"] = bool(len(winners) >= 3 and len(paths) >= 2)
    return verdict, trials


def cli():
    if not __debug__:
        raise ValueError("assertions required")
    a = argparse.ArgumentParser()
    a.add_argument("--root", type=Path, default=Path.cwd())
    a.add_argument("--runs", nargs="+", required=True)
    a.add_argument("--write", action="store_true")
    x = a.parse_args()
    archive = Archive(x.root)
    for name in x.runs:
        result, data = inspect(archive, name)
        print(json.dumps(result, ensure_ascii=False))
        if x.write:
            assert x.root.is_dir()
            out = x.root / "reports-ch1/results" / name
            out.mkdir(parents=True, exist_ok=False)
            (out / "chapter-proof.json").write_text(json.dumps(result, indent=1), encoding="utf8")
            (out / "steps.json").write_text(
                json.dumps(data, indent=1, ensure_ascii=False), encoding="utf8"
            )
            with (out / "chapters.csv").open("w", encoding="utf-8-sig", newline="") as f:
                keys = list(
                    dict.fromkeys(
                        k for q in data for k, v in q.items() if not isinstance(v, (dict, list))
                    )
                ) + ["route_text", "problem_count"]
                w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
                w.writeheader()
                for r in data:
                    w.writerow(
                        r
                        | dict(
                            route_text=" > ".join(r.get("route", [])),
                            problem_count=len(r.get("issues", [])),
                        )
                    )
        else:
            assert archive.read("reports-ch1/results/" + name + "/chapter-proof.json") == result


if __name__ == "__main__":
    cli()
