"""Live movement-only calibration. Retain the exact first observation with a new adversary."""

from common54 import *
from navigation54 import LocalGraph, gates


def tasks():
    return [
        dict(
            seed=z,
            name="no-target-" + str(i),
            arm="observe",
            limit=300,
            rep=1,
            lead=0,
            group="movement",
            keys=[],
            panel="empty",
        )
        for i, z in enumerate((32663, 177996, 176781, 299982))
    ]


def play(sess, env, t, emit):
    from capture54 import ready, send54

    s = ready(sess, env, t["seed"])
    t["map"] = s["map"]
    emit("spawn", state=s)
    graph = LocalGraph()
    t.update(frames=0, loss=0)
    while t["frames"] < t["limit"]:
        if s["enemyCount"]:
            return "encountered"
        opts = gates(s)
        if not opts:
            return "unknown"
        g = min(opts, key=lambda a: abs(a["dx"]) + abs(a["dy"])) | dict(kind="gate")
        graph.sample(s, t["frames"])
        route = graph.plan(g)
        cmd, reason = graph.navigate(s, t["frames"], g, route, True)
        if abs(g["dx"]) < 0.5 and abs(g["dy"]) < 0.6:
            return "reached"
        emit("decision", t=t["frames"], code=cmd, nav=reason, path=route, gate=g)
        for k in expand54(cmd):
            s = send54(sess, s, k)
            t["frames"] += 1
            emit("frame", key=k, state=s)
            if s["enemyCount"]:
                return "encountered"
    return "limit"
