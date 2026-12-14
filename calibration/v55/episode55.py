"""The same deterministic per-frame transducer is used for capture and independent replay."""

from common55 import *
from control55 import Controller, models
from evidence54 import receipt
from progress55 import available


class Run:
    def __init__(self, arm, s, need=1, limit=3800, nets=None):
        initial(s)
        self.c = Controller(arm, nets)
        self.c.observe(s, 0)
        self.prev = s
        self.t = 0
        self.need = need
        self.limit = limit
        self.level = 1
        self.begin = 0
        self.first = s["room"]
        self.map = s["map"]
        self.pending = None
        self.decision = None
        self.arrival = 0
        self.streak = 0
        self.response = False
        self.verified = 0
        self.restored = []
        self.crossings = []
        self.gates = []
        self.loss = self.heal = 0
        self.dt = 0.0
        self.keys = []

    def select(self):
        s = self.prev
        if not self.keys:
            if (
                self.pending is not None
                and self.t - self.pending > 112
                and s["room"] == self.first
                and not s["blocked"]
                and s["map"] == self.map
            ):
                self.pending = None
            if (
                self.t - self.begin >= self.limit
                and self.pending is None
                and self.level <= self.need
                and not self.arrival
            ):
                self.keys = [0]
                d = dict(t=self.t, code=0, task="deadline", nav="stop", base=0)
            elif self.pending is not None:
                d = dict(t=self.t, code=0, task="transition", nav="await_load", base=0)
            elif self.arrival and self.level > self.need:
                key = 0
                if not self.response and self.streak >= 6 and not s["blocked"]:
                    key = 1 if s["rays"][8] > s["rays"][0] else 2
                d = dict(
                    t=self.t,
                    code=key,
                    task="control_probe",
                    nav="move" if key else "settle",
                    base=key,
                )
            else:
                d = self.c.act(s, self.t)
                if (
                    self.arrival
                    and not self.response
                    and self.streak >= 6
                    and d["code"] == 0
                    and d["task"] in ("wave", "waiting")
                ):
                    d["code"] = 1 if s["rays"][8] > s["rays"][0] else 2
                    d["nav"] = "move_probe"
                    self.c.f.history.last = d["code"]
                if d["code"] == 98 and d["task"] == "exit":
                    assert (
                        d["confirmed"] is not None
                        and d["zero"] is not None
                        and s["cleared"]
                        and d["object"]["popup"]
                        and available(d["object"])
                    )
                    self.pending = self.t
                    self.gates.append(
                        dict(
                            level=self.level,
                            t=self.t,
                            hp=s["hp"],
                            gold=s["gold"],
                            items=s["items"],
                            cd=s["dashCd"],
                            empty=d["zero"],
                        )
                    )
            self.keys = expand54(d["code"])
            self.decision = d
            self.dt = 0.0
            self.foot = s["footX"]
        else:
            d = None
        return d, self.keys.pop(0)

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
            if s["held"] != wire54(key) and not s["blocked"]:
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
                (wire54(key) & 3)
                and s["held"] == wire54(key)
                and abs(s["footX"] - old["footX"]) > 0.025
                and (s["footX"] - old["footX"]) * (1 if wire54(key) & 2 else -1) > 0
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

    def summary(self):
        return dict(
            frames=self.t,
            passed=self.verified,
            gates=self.gates,
            loads=self.crossings,
            restored=self.restored,
            hp=self.prev["hp"],
            loss=self.loss,
            heal=self.heal,
            items=self.prev["items"],
            gold=self.prev["gold"],
            last=self.decision["task"] if self.decision else None,
            endx=self.prev["footX"],
        )


def episode(sess, env, t, emit, factory=Run):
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
            s = sess.call("step", mask=wire54(k), frames=1)["state"]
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
