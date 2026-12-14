"""Independent witness for successful chapter and practice runs.
Use only the standard library. Emit the exact ticks to inspect in the viewer.
"""

import argparse, sys, json, math, io, gzip, hashlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive, button, objects
from impact_view import revised
from independent_chapter import inspect, playable, unpack, registration


def corroborate(arc, n, e, also_practice=False):
    home = "reports-ch1/"
    root = home + "runs/" + n + "/"
    q = arc.read(home + "registration/" + n + ".json")
    session = arc.read(root + "session.json")
    trial = session["trials"][int(e["id"])]
    assert e["seed"] == trial["seed"]
    assert e["full"] or (also_practice and e["practice"] and e["response"])
    assert len(e["issues"]) == 0
    raw = arc.raw(root + trial["file"])
    label = hashlib.sha256(raw).hexdigest()
    assert label == trial["sha256"]
    f = 0
    prior = None
    controls = []
    chests = []
    doors = []
    claims = []
    updates = []
    act = 0
    starts = []
    ticks = {}
    boss_ids = set()
    event_deaths = set()
    counter_events = []
    active_boss = False
    for line in gzip.GzipFile(fileobj=io.BytesIO(raw)):
        d = json.loads(line)
        if d["kind"] == "intro":
            continue
        if d["kind"] == "spawn":
            prior = d["state"]
            first = prior["playerId"]
            assert (
                prior["hp"] == 100
                and prior["maxHp"] == 100
                and prior["skull"] == "Skul"
                and not prior["items"]
            )
            assert not any(prior["traits"]) and not prior["rookie"] and prior["difficulty"] == -1
            continue
        if d["kind"] == "decision":
            assert d["t"] == f
            act += 1
            continue
        assert d["kind"] == "frame"
        f += 1
        state = d["state"]
        if state["bossKills"] != prior["bossKills"]:
            counter_events.append([f, prior["bossKills"], state["bossKills"]])
        k = button(d["key"])
        assert not (k & 512)
        if state["playerId"]:
            assert state["playerId"] == first
        if state["map"] and state["chapter"] and state["playerId"] and state["room"] > 0:
            stamp = state["chapter"], state["room"]
            if stamp not in ticks:
                ticks[stamp] = f
                starts.append((f, *stamp))
        if k == 2048 and state["held"] == k:
            shown = [name.split("/")[0] for name, pop, gate in objects(prior) if pop]
            present = {name.split("/")[0] for name, pop, gate in objects(prior)}
            if "BossChest" in shown:
                chests.append(f)
            if active_boss and (
                "BossGate" in shown or ("BossGate" in present and "InteractionInvoker" in shown)
            ):
                doors.append(f)
            if shown:
                claims.append((f, prior["room"], shown))
        if prior["items"] != state["items"] and state["playerId"] == first:
            updates.append((f, list(state["items"])))
        for j, (uid, typ) in enumerate(zip(state["enemyIds"], state["enemyNames"], strict=True)):
            if typ in q["config"]["boss"]:
                boss_ids.add(uid)
                active_boss = True
        for row in state["events"]:
            if row["kind"] == "death" and row.get("dead") and row["src"] in boss_ids:
                event_deaths.add(row["src"])
        if prior["chapter"] == "Chapter2" and prior["playerId"] and prior["map"]:
            assert k in (0, 1, 2)
            if k:
                dx = state["footX"] - prior["footX"]
                controls.append(
                    dict(
                        t=f,
                        input=k,
                        held=state["held"],
                        dx=dx,
                        room=state["map"],
                        ready=playable(prior) and playable(state),
                        ack=(k == state["held"] and dx * (1 if k == 2 else -1) > 0.025),
                    )
                )
        prior = state
    assert e["kill"] and e["boss"] and e["response"] == e["frames"] == f and e["chapter_change"] < f
    checks = [m for m in controls if m["ready"] and m["ack"]]
    assert len(checks) == 1 and checks[0]["t"] == f and checks[0]["room"]
    assert prior["chapter"] == "Chapter2" and prior["hp"] > 0 and not prior["rookie"]
    assert not prior["revives"] and prior["skull"] == "Skul" and not prior["nextSkull"]
    assert boss_ids & event_deaths
    assert any(t == e["boss_count_event"] and after > before for t, before, after in counter_events)
    assert chests and doors and e["boss_count_event"] <= chests[0] < doors[-1] < e["chapter_change"]
    assert len(e["rooms"]) == len(e["gateproof"]) + 1
    assert all(
        a["valid_prompt"] and a["confirmed"]
        for a in e["gateproof"]
        if a["start"] in {m["room"] for m in e["rooms"] if m["active"]}
    )
    assert abs(100 + e["heal"] - e["loss"] - prior["hp"]) < 1.0e-4 and e["unresolved"] < 1.0e-5
    if not e["practice"]:
        assert e["mid_clear"] and e["entry"] and not trial["diagnostic_stop"]
        assert any(
            m["active"] and not m["mid"] and not m["boss"] and m["confirmed"] and m["hits"] > 0
            for m in e["rooms"]
        )
        assert e["rooms"][0]["map"].startswith("Entry(")
    return dict(
        name=n,
        id=e["id"],
        practice=e["practice"],
        sha=label,
        seed=e["seed"],
        frames=f,
        decisions=act,
        rooms=len(e["route"]),
        gates=len(e["gateproof"]),
        chest=chests,
        gate=doors,
        first_control=e["first_control"],
        contact=e["boss_first"],
        phase_start=e["phases"],
        actual_damage=e["phase_damage"],
        victory=e["boss_count_event"],
        counter_events=counter_events,
        chapter=e["chapter_change"],
        death_ids=sorted(event_deaths),
        control=checks[0],
        final_hp=prior["hp"],
        loss=e["loss"],
        restored=e["heal"],
        shield=e["shield"],
        items=updates,
        interactions=claims,
    )


def audit(root, names, practice=False):
    arc = Archive(root)
    found = []
    for n in names:
        result, rows = inspect(arc, n)
        original = arc.read("reports-ch1/results/" + n + "/chapter-proof.json")
        assert result == original
        proof = revised(arc, n)
        assert len(rows) == len(proof)
        for e, q in zip(rows, proof, strict=True):
            assert e["id"] == q["id"] and e["full"] == q["full"] and e["status"] == q["status"]
            if e["full"] or (practice and e.get("practice") and e.get("response")):
                if arc.exists("reports-ch1/outgoing/" + n + "/corrections.json"):
                    assert (
                        q["full"] == e["full"]
                        and q["issues"] == e["issues"]
                        and q["boss_count_event"] == e["boss_count_event"]
                    )
                    e["phase_damage"] = q["phase_damage"]
                found.append(corroborate(arc, n, e, practice))
        print(
            n,
            "full",
            result["full"],
            "allocated",
            result["total"],
            "kills",
            result["kill"],
            "arrival",
            result["boss"],
            flush=True,
        )
    assert found
    return found


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--output", type=Path)
    p.add_argument("--practice", action="store_true")
    p.add_argument("--runs", nargs="+", required=True)
    a = p.parse_args()
    data = audit(a.root, a.runs, a.practice)
    for x in data:
        print(
            x["name"],
            x["id"],
            "victory",
            x["victory"],
            "chest",
            x["chest"],
            "gate",
            x["gate"],
            "chapter",
            x["chapter"],
            "response",
            x["control"],
            flush=True,
        )
    if a.output:
        with a.output.open("x", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
