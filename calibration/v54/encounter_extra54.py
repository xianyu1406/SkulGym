"""One real client per protected session; transition inputs only after a verified goal."""

from common54 import *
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
        while t["frames"] < deadline:
            tick = t["frames"]
            if t["goal_tick"] and t["arm"] == "neutral":
                d = dict(t=tick, code=0, slot=None, nav="neutral", candidates=[])
            elif gate_sent:
                d = dict(t=tick, code=0, slot=None, nav="transition", candidates=[])
            elif t["goal_tick"] and not s["enemyCount"] and t["panel"] == "E":
                options = gates(s)
                goal = min(options, key=lambda q: abs(q["dx"]) + abs(q["dy"])) if options else None
                cmd = 0
                action = "wave_wait"
                if (
                    goal
                    and s["cleared"]
                    and not s["enemyCount"]
                    and goal["interactive"]
                    and tick - t["goal_tick"] >= 20
                ):
                    if (
                        (goal["popup"] or abs(goal["dx"]) < 0.55)
                        and abs(goal["dy"]) < 0.65
                        and s["grounded"]
                    ):
                        cmd = 98
                        action = "interact"
                        attempts += 1
                        gate_sent = True
                        post = 0
                        t["interaction"] = tick
                    else:
                        target = goal | dict(kind="gate")
                        ctrl.route.sample(s, tick)
                        cmd, action = ctrl.route.navigate(
                            s, tick, target, ctrl.route.plan(target), True
                        )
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
                s = send54(sess, s, k, transition=gate_sent)
                if gate_sent and (s["room"] != old["room"] or s["map"] != old["map"] or entry):
                    if not entry:
                        entry = t["frames"] + 1
                        t.update(new_map=s["map"], new_room=s["room"], entry=entry)
                    control = (
                        control + 1
                        if s["grounded"] and not s["blocked"] and s["dt"] > 0.016 and s["hp"] > 0
                        else 0
                    )
                    emit("arrival", key=k, state=s)
                    t["frames"] += 1
                    if control >= 10:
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
