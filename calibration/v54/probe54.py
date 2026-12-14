"""Development only. These reach tests are not policy trials."""

from common54 import *


def plans():
    return [
        dict(seed=z, name=name, keys=q)
        for z, name, q in [
            (6, "archer-reach", [2] * 130 + ([11] + [2] * 7) * 13 + [0] * 48),
            (6, "archer-wait", [2] * 91 + [0] * 184),
            (6, "archer-route", [2] * 87 + [5] + [2] * 22 + [5] + [2] * 11 + ([10] + [0] * 7) * 19),
            (17, "right-ledge", [2] * 68 + [5] + [2] * 20 + [5] + [2] * 26 + ([11] + [0] * 7) * 17),
            (17, "left-ledge", [1] * 71 + [4] + [1] * 21 + [4] + [1] * 28 + ([10] + [0] * 7) * 12),
            (729, "blocked", [2] * 150),
            (729, "above", [2] * 81 + [5] + [2] * 21 + [5] + [2] * 78 + ([11] + [0] * 7) * 10),
            (694, "ent-height", [2] * 95 + [5] + [2] * 22 + [5] + [2] * 75),
            (17, "jump", [3] + [0] * 21 + [3] + [0] * 92),
            (
                17,
                "sky-dash",
                [2] * 75
                + [5]
                + [2] * 20
                + [5]
                + [2] * 11
                + [8]
                + [0] * 21
                + [96]
                + [97] * 8
                + [0] * 45,
            ),
            (6, "floor-edge", [2] * 275),
        ]
    ]


def probe(sess, env, t, emit):
    from capture54 import ready, send54

    s = ready(sess, env, t["seed"])
    t["map"] = s["map"]
    emit("spawn", state=s)
    for code in t["keys"]:
        s = send54(sess, s, code)
        emit("probe", key=code, state=s)
        if s["hp"] <= 0 or s["outcome"]:
            break
    t.update(loss=s["taken"], x=s["x"], height=s["footY"], left=s["enemyCount"])
    return "observed"
