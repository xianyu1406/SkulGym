"""Secondary evidence. No policy parameter depends on these decisions."""

from common54 import *
from navigation54 import gates
from evidence54 import exit_state


def diagnostic(out):
    raw = csvread(out / "episodes.csv")
    table = csvread(out / "choices.csv")
    index = defaultdict(list)
    for row in table:
        index[row["phase"], row["id"]].append(row)
    output = []
    navigation = []
    exit_checks = []
    fail = []
    for v in raw:
        phase, id = v["phase"], v["id"]
        if phase == "A":
            continue
        d = index[phase, id]
        t = read(OUT / phase / "session.json")["trials"][int(id)]
        path = OUT / phase / t["file"]
        alive = t["ids"]
        person = next(stream(path))["state"]
        names = dict(zip(person["enemyIds"], person["enemyNames"]))
        actors = {q["uid"]: q for q in entities(person)}
        turn = 0
        start = None
        last = None
        first_hit = None
        first_attack = None
        xstart = None
        ystart = None
        target = alive[0]
        archer = next((k for k in alive if names[k] == "CarleonArcher"), None)
        if archer:
            target = archer
        scheduled = 0
        navsteps = []
        hits = []
        landed = []
        shots = []
        alarms = []
        rew = []
        exit_history = []
        for item in stream(path):
            kind = item["kind"]
            if kind == "prep":
                person = item["state"]
            if kind == "decision":
                if start is None:
                    start = person
                if item.get("warning"):
                    alarms.append(item["t"])
                if item.get("nav") in (
                    "jump",
                    "second_jump",
                    "air_dash",
                    "drop_request",
                    "air_attack",
                    "gate_drop",
                ):
                    navsteps.append((item["t"], item["nav"]))
                if item.get("objective_only"):
                    scheduled += 1
                if item.get("nav") in ("claim", "interact"):
                    rew.append([item["t"], item["nav"]])
            if kind != "frame":
                continue
            turn += 1
            state = item["state"]
            if not person["grounded"] and state["grounded"]:
                landed.append([turn, round(state["x"], 3), round(state["footY"], 3)])
            if any(e["kind"] == "fire" and e["src"] == target for e in state["events"]):
                shots.append(turn)
            if item["attack"] and first_attack is None:
                first_attack = turn
            if any(q[0] == target for q in item["hits"]):
                hits.append(turn)
                if first_hit is None:
                    first_hit = (
                        turn,
                        round(state["x"], 4),
                        round(state["footY"], 4),
                        state["grounded"],
                        item["key"],
                        state["hp"],
                    )
            if phase in ("E", "R") and (
                state["cleared"] or not state["enemyCount"] or item["key"] == 98
            ):
                exit_history.append(dict(t=turn, objects=state["enemyNames"], **exit_state(state)))
            person = state
        tag = {k: v[k] for k in ("phase", "name", "arm", "rep", "id", "seed", "win", "loss")}
        if not start:
            continue
        if phase == "B" and archer:
            selected = next((q for q in d if int(q["uid"]) == archer), None)
            alt = next((q for q in d if q["changed"] == "True"), None)
            output.append(
                tag
                | dict(
                    selected=selected["tick"] if selected else None,
                    first_attack=first_attack,
                    first_hit=first_hit[0] if first_hit else None,
                    first_id=v["hit_id"],
                    first_kill=v["first_kill_class"],
                    archer_died=v["first_archer_death"],
                    archer_fire=shots,
                    changed_at=alt["tick"] if alt else None,
                    goal=archer,
                    start_distance=round(
                        next((q["dx"] for q in entities(start) if q["uid"] == archer), 0), 4
                    ),
                    chosen_key=d[0]["code"] if d else None,
                )
            )
        if phase in ("C", "E", "X", "D", "R", "H"):
            navigation.append(
                tag
                | dict(
                    chosen=target,
                    x=start["x"],
                    y=start["footY"],
                    target_x=actors[target]["x"],
                    target_y=actors[target]["y"],
                    first_hit=first_hit,
                    air_hit=int(first_hit is not None and not first_hit[3]),
                    landings=landed,
                    actions=navsteps,
                    jumps=sum(k == "jump" for _, k in navsteps),
                    doubles=sum(k == "second_jump" for _, k in navsteps),
                    air_dash=sum(k == "air_dash" for _, k in navsteps),
                    warnings=len(alarms),
                    deferred=scheduled,
                    remaining=t.get("remaining"),
                )
            )
        if phase in ("E", "R"):
            exit_checks.append(
                tag
                | dict(
                    zero=next(
                        (q["t"] for q in exit_history if q["empty"] and q["remaining"] == 0), None
                    ),
                    at_end=person["enemyNames"],
                    interactions=rew,
                    simultaneous=sum(q["signal"] for q in exit_history),
                    pulse=t.get("interaction"),
                    gate=t.get("gate_evidence"),
                    entry=t.get("room_frame"),
                    room=t.get("new_room"),
                    map=t.get("new_map"),
                    restored=t.get("recovered"),
                    displaced=t.get("command_observed"),
                    confirmed=t.get("exit_confirmed"),
                )
            )
        if not int(v["win"]) or phase in ("E", "R") and not int(v["exit"]):
            off = next((q for q in d if q["goal"] == "False"), None)
            fail.append(
                tag
                | dict(
                    status=t["status"],
                    first_optional=off["tick"] if off else None,
                    kind=off["species"] if off else None,
                    end_x=person["x"],
                    end_y=person["y"],
                    end_count=person["enemyCount"],
                    nav=navsteps[-2:],
                    loss_source=v.get("keeper"),
                )
            )
    for n, j in [
        ("archer", output),
        ("navigation", navigation),
        ("exit-proof", exit_checks),
        ("failed-objectives", fail),
    ]:
        csvout(out / (n + ".csv"), j)
    print("extra evidence", len(output), len(navigation), len(fail), flush=True)
