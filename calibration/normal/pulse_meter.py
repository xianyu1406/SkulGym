"""Small, one-way status sidecar. Never read by a live controller.
The immutable raw frame stream, not this display, is the audit source.
"""

from basech import atomic, typed, now
from collections import Counter
from time import perf_counter


class Meter:
    def __init__(self, folder, name, i):
        self.folder = folder
        self.name = name
        self.i = i
        self.timeline = folder / f"{i:04d}.progress.jsonl"
        self.status = folder / "pulse.json"
        self.birth = perf_counter()
        self.episode_loss = 0.0
        self.episode_gain = 0.0
        self.blocked = 0.0
        self.room = None
        self.route = Counter()
        self.last_written = -400
        self.t = 0
        self.task = None
        self.last_contact = None
        self.last_hit = None
        self.warn = False
        self.last = None

    def track(self, kind, r, stream):
        if self.warn:
            return
        if kind == "decision":
            self.task = (r["task"], r.get("nav"), r.get("defense"), r["code"])
            self.route[r.get("nav")] += 1
            return
        if kind != "frame":
            return
        s = r["state"]
        self.t += 1
        t = self.t
        self.episode_loss += r["ledger"]["damage"]
        self.episode_gain += r["ledger"]["heal"]
        self.blocked += r["ledger"]["shield"]
        if r["ledger"]["damage"]:
            self.last_contact = t
        if r.get("dealt"):
            self.last_hit = t
        entered = r.get("arrived") or self.room != s["room"]
        if entered:
            self.room = s["room"]
            self.route.clear()
        if not entered and t - self.last_written < 640 and not s["outcome"]:
            return
        foes = []
        for j, (uid, k) in enumerate(zip(s["enemyIds"], s["enemyNames"])):
            u = s["enemies"][13 * j : 13 * j + 13]
            if len(u) < 6 or u[4] <= 0 or u[5] == 3000:
                continue
            foes.append(
                [
                    k,
                    round(u[4], 1),
                    round(u[5], 1),
                    s["enemyMotionClips"][j],
                    round(u[0], 1),
                    round(u[1], 1),
                ]
            )
        q = dict(
            name=self.name,
            index=self.i,
            at=now(),
            t=t,
            chapter=s["chapter"],
            room=self.room,
            map=s["map"],
            hp=s["hp"],
            cap=s["maxHp"],
            wallet=s["gold"],
            gear=s["items"],
            essence=s.get("essence"),
            loss=self.episode_loss,
            gains=self.episode_gain,
            absorbed=self.blocked,
            pos=[round(s["footX"], 2), round(s["footY"], 2)],
            foes=foes[:6],
            count=s["enemyCount"],
            task=self.task,
            routes=self.route.most_common(4),
            cleared=s["cleared"],
            speed=round(t / max(perf_counter() - self.birth, 0.001), 1),
            last_hit=self.last_hit,
            last_injury=self.last_contact,
            outcome=s["outcome"],
            provisional=True,
        )
        self.last_written = t
        stream.flush()
        atomic(self.status, q)
        with self.timeline.open("a", encoding="utf8") as f:
            f.write(typed(q) + "\n")
