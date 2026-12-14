"""Fixed assignment drives preparation only. Every scored action is inferred from the current observation."""

from common53 import *
from pilot52 import expand, sense_real
from threat53 import actors, Driver
from capture53 import ready, send
from score52 import bind, damage, world


def assemble(name):
    plan = read(OUT / (name + "-order.json"))
    if name in ("exam", "follow", "supplement", "timing"):
        confirm(name)
    nets = actors(name in ("exam", "follow", "supplement", "timing"))

    def episode(sess, env, t, emit):
        s = ready(sess, env, t["seed"])
        t["map"] = s["map"]
        ids = bind(s)
        t["ids"] = ids
        emit("spawn", state=s, ids=ids)
        if t["map"] != t["room"] or len(ids) != t["count"]:
            return "binding"
        driver = Driver(nets, t["arm"], ids)
        pilot = driver.core
        driver.tracker.observe(s)
        for key in t["keys"]:
            s = send(sess, s, key)
            driver.tracker.observe(s)
            dash = any(
                e["kind"] == "start" and e["src"] == s["playerId"] and e["tag"] == "Dash"
                for e in s["events"]
            )
            pilot.h.tick(dash, s["dashReady"])
            emit("prep", state=s, key=key)
        t.update(prefix_loss=s["taken"], loss=0)
        raw = sense_real(s, ids)
        emit("initial", visible=raw, cd=s["dashCd"], uses=pilot.h.uses, window=pilot.h.window)
        if (
            s["taken"]
            or not s["grounded"]
            or s["blocked"]
            or s["hp"] != 100
            or not all(raw["objects"][:3])
        ):
            return "invalid"
        if t["arm"] == "screen":
            return "ready"
        absent = [0] * len(ids)
        t["frames"] = 0
        while t["frames"] < t["limit"]:
            decision = driver.act(s, raw)
            emit("decision", t=t["frames"], **decision)
            foot = s["footX"]
            dt = 0
            for key in expand(decision["code"], 4):
                prev = s
                s = send(sess, s, key)
                driver.tracker.observe(s)
                dt += s["dt"]
                d = damage(s, ids, prev)
                t["loss"] += d["loss"]
                t["frames"] += 1
                raw = sense_real(s, ids)
                before = pilot.slot
                issue = d["unverified"] or bool(set(d["killed"]) & pilot.dead)
                pilot.tick(raw, d["dash"], d["killed"])
                for i, u in enumerate(ids):
                    if i in pilot.dead:
                        raw["objects"][i] = None
                    elif raw["objects"][i] is None:
                        absent[i] += 1
                        if absent[i] > 4:
                            issue = True
                    else:
                        absent[i] = 0
                emit("frame", key=key, state=s, before=before, after=pilot.slot, **d)
                if issue:
                    return "binding"
                if s["hp"] <= 0:
                    return "dead"
                if pilot.slot == -1:
                    t.update(triple=t["frames"], tracker=dict(driver.tracker.stats))
                    if name == "follow":
                        for j in range(150):
                            if s["outcome"] or s["hp"] <= 0:
                                break
                            s = send(sess, s, 0)
                            emit("after", state=s, key=0)
                    return "clean" if not t["loss"] else "damaged"
                if s["outcome"]:
                    return "room_change"
                if t["frames"] >= t["limit"]:
                    return "timeout"
            pilot.vx = (s["footX"] - foot) / dt
        return "timeout"

    return plan, episode


def confirm(name):
    lock = read(OUT / (name + "-lock.json"))
    verify(lock["files"])
