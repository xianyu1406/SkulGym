"""Stage evidence. No clock timeout is allowed to declare end of combat."""

from common55 import *


def available(o):
    return o["active"] and o["interactive"]


class Wave:
    def __init__(self):
        self.zero = None
        self.clear = None
        self.confirmed = None
        self.wave = 0
        self.last_count = 0
        self.seen = set()
        self.revoked = 0
        self.kind = "entry"
        self.received = False
        self.hostile_seen = False

    def observe(self, s, t, claimed=False):
        previous = self.kind
        others = list(obj(s))
        ready_gate = any(o["gate"] and available(o) for o in others)
        reward = any("/MapReward/" in o["name"] and available(o) for o in others)
        fixtures = bool(
            s["enemyCount"]
            and s["enemyCount"] == len(s["enemyNames"])
            and s["cleared"]
            and claimed
            and self.zero is not None
            and ready_gate
            and all(a["kind"] == "Unspecified" and a["hp"] >= 2999 for a in entities(s))
        )
        count = 0 if fixtures else s["enemyCount"]
        if not s["cleared"] or count:
            if self.zero is not None:
                self.revoked += 1
            self.zero = self.confirmed = None
        if count:
            if not self.last_count:
                self.wave += 1
            self.seen.update(s["enemyIds"])
            self.hostile_seen = True
            self.kind = "engaged"
        elif not s["cleared"]:
            self.kind = "between"
        else:
            if self.zero is None:
                self.zero = t
            self.kind = "quiet"
            if self.hostile_seen and (reward or ready_gate):
                self.kind = "reward" if reward else "gate"
                if self.confirmed is None:
                    self.confirmed = t
        self.last_count = count
        return self.kind != previous
