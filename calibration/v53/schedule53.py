"""Legal prefix screening. The screening driver never evaluates the policies on reserved sessions."""

from common53 import *
from score52 import bind
from pilot52 import sense_real
import random


def case(name, z, q, tag, arm="screen", rep=1):
    return dict(
        seed=z,
        name=name,
        arm=arm,
        group=tag,
        lead=0,
        rep=rep,
        keys=q,
        hash=digest(q),
        count=4 if z == 17 else 8,
        room="06(Clone)" if z == 17 else "24(Clone)",
        limit=720,
    )


def sets():
    old = {
        digest(q["keys"])
        for n in ("screen", "dev", "timing")
        for q in read(V52 / (n + "-order.json"))
    }
    cases = []

    def add(z, q, tag):
        if digest(q) in old:
            return
        old.add(digest(q))
        cases.append(case("N%02d" % len(cases), z, q, tag))

    for d, n, rest in [
        (1, 2, 3),
        (2, 3, 6),
        (1, 7, 8),
        (2, 10, 6),
        (1, 12, 4),
        (2, 15, 3),
        (1, 17, 5),
        (2, 20, 6),
        (1, 24, 2),
        (2, 25, 1),
    ]:
        add(17, [0] * rest + [d] * n, "normal")
    for d, n, rest in [(2, 32, 14), (1, 35, 10), (2, 48, 7), (1, 54, 4), (2, 63, 1), (1, 68, 3)]:
        add(17, [0] * rest + [d] * n, "relay")
    for d, n, m in [(1, 18, 28), (2, 22, 27), (1, 31, 24), (2, 44, 22), (2, 30, 26), (1, 28, 22)]:
        add(17, [d] * n + [d + 6] + [0] * 15 + [9 - d] + [0] * m, "cooldown")
    for d, n, m in [(2, 27, 47), (1, 17, 61), (2, 39, 49), (1, 31, 51)]:
        add(17, [d] * n + [3 - d] * m, "cross")
    for n, r in [
        (24, 9),
        (53, 5),
        (79, 10),
        (92, 8),
        (96, 12),
        (102, 15),
        (110, 11),
        (121, 4),
        (112, 19),
    ]:
        add(694, [2] * n + [0] * r, "extra" if n < 95 else "cluster")
    for n, m, d in [(58, 17, 8), (70, 23, 7), (72, 20, 8), (74, 14, 7), (81, 12, 7)]:
        add(694, [2] * n + [8] + [0] * 16 + [d] + [0] * m, "trade")
    for n, m in [(97, 86), (110, 78), (108, 94), (106, 90), (95, 104)]:
        add(694, [2] * n + ([9] + [0] * 7) * (m // 8) + [0] * (m % 8), "finish")
    rng = random.Random(5312)
    screen = []
    for rep in (1, 2):
        block = [q | dict(rep=rep) for q in cases]
        rng.shuffle(block)
        screen += block
    for z, program in (
        (17, [0] * 245),
        (17, [1] * 43 + [0] * 189),
        (17, [2] * 47 + [0] * 198),
        (694, [0] * 207),
        (694, [2] * 87 + [0] * 129),
        (694, [2] * 123 + [0] * 110),
    ):
        screen.append(case("passive-%02d" % len(screen), z, program, "waiting", "idle"))
    write(OUT / "screen-order.json", screen)
    print(len(screen))


def screen(sess, env, t, emit):
    from capture53 import ready, send

    s = ready(sess, env, t["seed"])
    t["map"] = s["map"]
    ids = t["ids"] = bind(s)
    emit("spawn", state=s, ids=ids)
    if s["map"] != t["room"] or len(ids) != t["count"]:
        return "binding"
    for key in t["keys"]:
        s = send(sess, s, key)
        emit("prep", key=key, state=s)
        if not s["hp"] or s["outcome"]:
            break
    raw = sense_real(s, ids)
    t.update(
        prefix_loss=s["taken"],
        x=s["x"],
        cd=round(s["dashCd"] * 42),
        alive=sum(q != None for q in raw["objects"][:3]),
    )
    if t["arm"] == "idle":
        return "passive"
    return (
        "ready"
        if not s["taken"]
        and not s["blocked"]
        and s["hp"] == 100
        and s["grounded"]
        and all(raw["objects"][:3])
        else "invalid"
    )


if __name__ == "__main__":
    sets()
