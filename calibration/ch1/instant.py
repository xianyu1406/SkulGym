"""Explicit input adapter for authorized skill controls.
The V5.5 frame transition logic below is retained verbatim except for the wire
encoding. Runner.tick() still reconstructs V5.6 health for every frame.
"""

from basech import *
from episode55 import Run
from evidence54 import receipt
from grade import mask


class Expanded(Run):
    def tick(self, key, s):
        self.t += 1
        old = self.prev
        self.prev = s
        phase = self.level
        crossing = self.pending is not None
        if not crossing:
            if s["room"] != self.first or s["map"] != self.map:
                raise ValueError("unrequested transition")
            if s["frame"] != old["frame"] + 1 or old["unityFrame"] + 1 != s["unityFrame"]:
                raise ValueError("skipped game frame")
            if s["held"] != mask(key) and not s["blocked"]:
                raise ValueError("unacknowledged input")
        arrived = crossing and s["room"] != self.first and natural(s)
        if crossing:
            event = receipt(old, s, self.c.seen)
            if arrived:
                self.first = s["room"]
                self.map = s["map"]
                self.level += 1
                self.crossings.append(
                    dict(
                        t=self.t,
                        room=s["room"],
                        map=s["map"],
                        hp=s["hp"],
                        items=s["items"],
                        gold=s["gold"],
                        cd=s["dashCd"],
                        level=phase,
                    )
                )
                self.arrival = self.t
                self.begin = self.t
                self.streak = 0
                self.response = False
                self.pending = None
                self.keys = []
                self.c.reset_area()
                self.c.observe(s, self.t)
                self.c.speed = 0
            elif self.t - self.pending > 460:
                return dict(level=phase, transition=True, **event), "load_timeout"
        else:
            event = self.c.tick(old, s, self.t)
            self.dt += s["dt"]
            if not self.keys:
                self.c.speed = (s["footX"] - self.foot) / max(0.001, self.dt)
        event.update(
            level=phase,
            transition=crossing,
            arrived=arrived,
            heal=max(0, s["hp"] - old["hp"] + event["loss"]),
            responsive=False,
        )
        self.loss += event["loss"]
        self.heal += event["heal"]
        if (s["skull"] and s["skull"] != "Skul") or s.get("nextSkull"):
            return event, "character_change"
        if self.arrival and not crossing:
            self.streak = (
                self.streak + 1 if not s["blocked"] and s["hp"] > 0 and s["dt"] > 0.016 else 0
            )
            if (
                (mask(key) & 3)
                and s["held"] == mask(key)
                and abs(s["footX"] - old["footX"]) > 0.025
                and (s["footX"] - old["footX"]) * (1 if mask(key) & 2 else -1) > 0
                and not s["blocked"]
            ):
                self.response = True
                event["responsive"] = True
            if self.streak >= 10 and self.response:
                self.verified += 1
                self.restored.append(
                    dict(
                        level=self.level - 1, t=self.t, hp=s["hp"], gold=s["gold"], items=s["items"]
                    )
                )
                self.arrival = 0
                if self.verified >= self.need:
                    return event, "passed"
            if self.arrival and self.t - self.arrival > 200:
                return event, "control_timeout"
        if s["hp"] <= 0 and not crossing:
            return event, "dead"
        if not crossing and s["outcome"]:
            return event, "end"
        if self.t - self.begin >= self.limit and self.pending is None and not self.arrival:
            return event, "timeout"
        if self.t > self.need * (self.limit + 460) + 220:
            return event, "absolute_timeout"
        return event, None


def episode(sess, env, t, emit, factory):
    from capture55 import ready

    spawn = ready(sess, env, t, emit)
    if t.get("expected", spawn["map"]) != spawn["map"]:
        return "map_mismatch"
    run = factory(t["arm"], spawn, t["need"], t["limit"])
    try:
        while True:
            d, k = run.select()
            if d:
                emit("decision", **d)
            s = sess.call("step", mask=mask(k), frames=1)["state"]
            try:
                event, reason = run.tick(k, s)
            except Exception:
                emit("error", state=s, key=k)
                raise
            emit("frame", key=k, state=s, **event)
            if reason:
                return reason
    finally:
        t.update(run.summary())
