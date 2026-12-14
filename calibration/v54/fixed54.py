"""One real client per protected session; transition inputs only after a verified goal."""

from common54 import *
from controls54 import expand54
from capture54 import ready, send54
from screen54 import roster
from evidence54 import receipt, exit_state
from pilot54 import weights, manual, gates
from adjust54 import Alternate as Board


def assemble(name):
    plan = read(OUT / (name + "-order.json"))
    net = weights()
    tuned = None
    if any(q["arm"] in ("tuned", "budget") for q in plan):
        tuned = np.asarray(read(CFG / "selected.json")["selected"]["parameters"], np.float32)

    def episode(sess, env, t, emit):
        s = ready(sess, env, t["seed"])
        ids = roster(s, t["task"])
        t.update(
            map=s["map"],
            ids=ids,
            player=s["playerId"],
            spawn_room=s["room"],
            loss=0,
            frames=0,
            kill_order=[],
            goal_tick=None,
            exit_confirmed=False,
        )
        emit("spawn", ids=ids, state=s)
        if t["room"] != s["map"] or len(ids) != t["count"]:
            return "binding"
        theta = tuned if t["arm"] in ("tuned", "budget") else manual()
        ctrl = Board(ids, t["arm"], net, theta, t["task"], t["panel"])
        ctrl.register(s)
        for k in t["keys"]:
            old = s
            s = send54(sess, s, k)
            ctrl.register(s)
            d = receipt(old, s, ctrl.seen)
            ctrl.history.tick(d["dash"], s["dashReady"])
            emit("prep", key=k, state=s)
        t["prefix_loss"] = s["taken"]
        if not set(ids) <= set(s["enemyIds"]) or s["taken"] or not s["grounded"] or s["blocked"]:
            return "invalid"
        deadline = t["limit"]
        gate_sent = False
        post = 0
        entry = 0
        control = 0
        attempts = 0
        last_claim = -100
        claim_attempts = 0
        response = None
        avoided = None
        stalled = 0
        while t["frames"] < deadline:
            cleared_now = s["cleared"] and not s["enemyCount"]
            fixtures = (
                bool(t.get("claims"))
                and s["cleared"]
                and all(q["kind"] == "Unspecified" and q["hp"] >= 2999 for q in entities(s))
            )
            if cleared_now and t["goal_tick"]:
                t.setdefault("zero_tick", t["frames"])
            reward_open = bool(
                t.get("zero_tick")
                and fixtures
                and any(g["active"] and g["interactive"] for g in gates(s))
            )
            tick = t["frames"]
            if t["goal_tick"] and t["arm"] == "neutral":
                d = dict(t=tick, code=0, slot=None, nav="neutral", candidates=[])
            elif gate_sent:
                code = 0
                if (
                    entry
                    and control >= 6
                    and response is None
                    and s["map"]
                    and s["room"] != t["spawn_room"]
                ):
                    code = 2 if s["rays"][0] >= s["rays"][8] else 1
                    response = (s["footX"], code)
                    t["control_probe"] = tick
                d = dict(t=tick, code=code, slot=None, nav="transition", candidates=[])
            elif t["goal_tick"] and (not s["enemyCount"] or reward_open) and t["panel"] == "E":
                options = [u for u in gates(s) if u["active"] and u["interactive"]]
                awards = []
                for num, kind in enumerate(s["objectNames"]):
                    rect = s["objects"][6 * num : 6 * num + 6]
                    if "/MapReward/" in kind and rect[2] and rect[3] and not rect[5]:
                        awards.append(
                            dict(
                                x=s["x"] + rect[0],
                                y=s["y"] + rect[1],
                                dx=rect[0],
                                dy=rect[1],
                                interactive=True,
                                active=True,
                                popup=bool(rect[4]),
                                award=kind,
                            )
                        )
                if len(options) > 1 and avoided is not None:
                    options = [q for q in options if abs(q["x"] - avoided) > 1]
                claiming = bool(not options and awards)
                staging = not options and not awards
                options = options or awards or gates(s)
                goal = min(options, key=lambda q: abs(q["dx"]) + abs(q["dy"])) if options else None
                cmd = 0
                action = "wave_wait"
                if (
                    goal
                    and s["cleared"]
                    and (not s["enemyCount"] or reward_open)
                    and goal["interactive"]
                    and tick - t["goal_tick"] >= 20
                ):
                    if (
                        (goal["popup"] or abs(goal["dx"]) < 0.16)
                        and abs(goal["dy"]) < 0.65
                        and s["grounded"]
                    ):
                        if staging:
                            action = "enter_reward_zone"
                        elif claiming:
                            if tick - last_claim >= 18 and not s["blocked"] and claim_attempts < 4:
                                cmd = 98
                                action = "claim"
                                last_claim = tick
                                claim_attempts += 1
                                t.setdefault("claims", []).append(tick)
                        elif not goal["popup"]:
                            stalled += 1
                            action = "confirm_prompt"
                            if stalled >= 6:
                                avoided = goal["x"]
                                stalled = 0
                        else:
                            avoided = goal["x"]
                            cmd = 98
                            action = "interact"
                            attempts += 1
                            gate_sent = True
                            post = 0
                            t["interaction"] = tick
                            t["gate_evidence"] = dict(
                                empty=s["cleared"],
                                count=s["enemyCount"],
                                names=s["enemyNames"],
                                popup=goal["popup"],
                                active=goal["active"],
                                interactive=goal["interactive"],
                                claims=claim_attempts,
                            )
                    else:
                        stalled = 0
                        target = goal | dict(kind="gate")
                        ctrl.route.sample(s, tick)
                        cmd, action = ctrl.route.navigate(
                            s, tick, target, ctrl.route.plan(target), True
                        )
                        if not cmd and abs(goal["dy"]) < 0.55 and abs(goal["dx"]) >= 0.16:
                            cmd = 2 if goal["dx"] > 0 else 1
                d = dict(t=tick, code=cmd, slot=None, nav=action, candidates=[], gate=goal)
            else:
                d = ctrl.act(s, tick)
            emit("decision", **d)
            foot = s["footX"]
            dt = 0
            for k in expand54(d["code"]):
                if t["panel"] == "D" and t["arm"] == "neutral" and t["goal_tick"]:
                    k = 0
                old = s
                s = send54(sess, s, k, transition=gate_sent or d["nav"] == "claim")
                if gate_sent and (s["room"] != old["room"] or s["map"] != old["map"] or entry):
                    if not entry:
                        entry = t["frames"] + 1
                        t.update(new_map=s["map"], new_room=s["room"], entry=entry)
                    if s["room"] != t["spawn_room"] and s["map"] and not t.get("room_frame"):
                        t.update(room_frame=t["frames"] + 1, new_map=s["map"], new_room=s["room"])
                    control = (
                        control + 1
                        if s["grounded"] and not s["blocked"] and s["dt"] > 0.016 and s["hp"] > 0
                        else 0
                    )
                    emit("arrival", key=k, state=s)
                    t["frames"] += 1
                    if (
                        response is not None
                        and s["held"] == response[1]
                        and abs(s["footX"] - response[0]) > 0.025
                    ):
                        t["command_observed"] = True
                    if (
                        control >= 10
                        and t.get("command_observed")
                        and t.get("room_frame")
                        and t.get("gate_evidence", {}).get("popup")
                    ):
                        t.update(exit_confirmed=True, recovered=t["frames"])
                        return "exited"
                    if t["frames"] >= deadline:
                        return "transition_timeout"
                    continue
                if gate_sent:
                    post += 1
                    if post > 150 and attempts < 3 and not s["blocked"]:
                        gate_sent = False
                ctrl.register(s)
                ev = receipt(old, s, ctrl.seen)
                if set(ev["deaths"]) & ctrl.dead:
                    raise RuntimeError("repeated death evidence")
                t["frames"] += 1
                dt += s["dt"]
                t["loss"] += ev["loss"]
                ctrl.tick(s, ev, t["frames"])
                t["kill_order"].extend(ev["deaths"])
                emit("frame", key=k, state=s, **ev)
                if any(v in ids for v in ev["unverified"]) or any(
                    ctrl.absent[v] > 4 for v in ids if v not in ctrl.dead
                ):
                    return "binding"
                done = (
                    set(ids) <= ctrl.dead
                    if t["task"] not in ("high", "beyond")
                    else any(u in ids for u, *tail in ev["hits"])
                )
                if done and not t["goal_tick"]:
                    t.update(
                        goal_tick=t["frames"],
                        goal_loss=t["loss"],
                        alive_goal=bool(s["hp"] > 0),
                        remaining=s["enemyCount"],
                    )
                    ctrl.after = True
                    if t["panel"] == "D":
                        deadline = t["frames"] + 150
                    elif t["panel"] != "E":
                        return (
                            "clean"
                            if not t["loss"] and s["hp"] > 0
                            else "damaged"
                            if s["hp"] > 0
                            else "dead"
                        )
                if s["hp"] <= 0:
                    return "dead"
                if s["outcome"]:
                    return "end"
                if t["frames"] >= deadline:
                    return "continued" if t["goal_tick"] and t["panel"] == "D" else "timeout"
            ctrl.speed = (s["footX"] - foot) / max(dt, 1e-5)
        return "timeout"

    return plan, episode
