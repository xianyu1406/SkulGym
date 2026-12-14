"""Bounded single-episode director. No resets inside a run. Inputs are pulses.
A completion of movement into chapter 2 is a stop, not a verdict on chapter 1.
The latter is evaluated off-line from the full evidence including the tree.
"""

from journey import *
from score55 import geometry
from basech import typed
from handoff import Clearing


def settings():
    p = Path(__file__).resolve().parents[2] / "configs/ch1/chapter.json"
    return read(p)


def loadable(s):
    return bool(
        s
        and s.get("map")
        and s.get("dt", 0) > 0
        and s.get("chapter")
        and s.get("skull")
        and s.get("playerId")
        and s.get("room")
    )


def skill(s):
    return dict(
        hp=s["hp"],
        gold=s["gold"],
        items=s["items"],
        shield=s["shield"],
        cap=s["maxHp"],
        essence=s.get("essence"),
        skill1=s.get("skill1"),
        skill2=s.get("skill2"),
    )


def safe_state(s):
    return (
        not s["rookie"]
        and s["difficulty"] == -1
        and not any(s["traits"])
        and not s["revives"]
        and (not s["skull"] or s["skull"] == "Skul")
        and not s.get("nextSkull")
    )


def guard(code):
    m = mask(code)
    if m < 0 or m >= 1 << 18 or m & 3 == 3 or m & 12 == 12 or m & (1 << 9):
        raise ValueError("invalid actions or skull switch")
    return m


class Director:
    def __init__(self, s, ticket, conf=None):
        conf = settings() if conf is None else conf
        self.mode = ticket["arm"]
        self.setup = ticket["entry"]
        self.final = ticket.get("panel") == "chapter-eval"
        self.practice = self.setup == "boss"
        self.treatment = ticket.get("practice_control")
        self.observer = None
        if self.treatment:
            if self.final or not self.practice:
                raise ValueError("practice policy outside isolated diagnostics")
            from observe_encounter import Observer

            self.observer = Observer(self.treatment)
        self.cap = conf["budgets"]
        self.stop_at = ticket.get("diagnostic_stop", "")
        self.config = conf
        from giant import Striker

        self.boss_logic = Striker(self.config["boss"])
        self.tap = 0
        self.t = 0
        self.zone = None
        self.closed = []
        self.actor = s["playerId"]
        self.aim = Whole(self.mode)
        self.pending = None
        self.active = False
        self.prev = s
        self.keys = []
        self.dec = None
        self.first = None
        self.ready = None
        self.notices = []
        self.failure = ""
        self.gates = []
        self.automated = []
        self.foreign = None
        self.received = None
        self.gaps = []
        self.dialog_tick = None
        self.answers = 0
        self.last_dialogue = -50
        self.purchases = []
        self.loss = self.gain = self.shield = self.extra = self.delta = 0.0
        self.dmg = 0
        self.receipts = 0
        self.history = []
        self.last_sample = 0.0
        self.latest = s
        self.standing = 0
        self.warning = None
        self.leg = 1
        self.rejected = []
        if self.practice:
            if (
                self.final
                or not usable(s)
                or s["chapter"] != "Chapter1"
                or not safe_state(s)
                or s["hp"] != 100
                or s["items"]
            ):
                raise ValueError("invalid practice start")
        elif self.setup != "entry" or not opening(s):
            raise ValueError("entry, not first combat or a partial run, required")
        self.enter(s, initial=True)

    def enter(self, s, initial=False):
        if self.zone:
            self.archive_zone()
            self.leg += 1
        self.zone = Zone(s, self.t)
        self.completion = Clearing()
        self.keys = []
        self.active = True
        self.aim.reset_area()
        self.aim.speed = 0
        self.aim.f.head[:] = 0
        self.aim.f.history.last = 0
        self.aim.observe(view(s), self.t)
        self.aim.g.last_expand = self.t
        self.zone.sense(s, self.t, initial and not self.practice, self.config)
        self.last_dialogue = -50
        self.answers = 0
        if s["chapter"] == "Chapter2":
            self.foreign = self.t
        if self.pending is not None:
            first = self.pending
            self.gates.append(
                first
                | dict(
                    entry=self.t,
                    target=s["map"],
                    room_after=s["room"],
                    chapter_after=s["chapter"],
                    after=inv(s),
                )
            )
        elif not initial:
            self.automated.append(
                dict(
                    t=self.t, target=s["map"], room=s["room"], chapter=s["chapter"], observed=inv(s)
                )
            )
        self.pending = None

    def archive_zone(self):
        self.closed.append(self.zone.report())
        self.purchases.extend(self.aim.supply.outcomes)

    def trace(self, name, **props):
        self.notices.append(dict(t=self.t, event=name, **props))

    def key(self):
        s = self.prev
        t = self.t
        a = self.zone
        if self.foreign is not None:
            # No exploration, attack, interaction or continued play beyond a control receipt.
            if control(s):
                k = 1 if s["rays"][8] > s["rays"][0] else 2
                return cmd(t, "chapter_response", k, "response_only")
            return cmd(t, "chapter_response", 0, "waiting_control")
        if not self.active:
            return cmd(t, "transition", 0, "no_character")
        if self.aim.finish_started is not None and not s["blocked"] and not s["dialogue"]:
            return cmd(t, "transition", 0, "await_chapter")
        if self.dialog_tick is not None and not s.get("dialogue"):
            self.dialog_tick = None
            self.answers = 0
        if s.get("dialogue") or (
            s["blocked"] and not self.pending and t - a.start > 45 and not s.get("outcome")
        ):
            if self.dialog_tick is None:
                self.dialog_tick = t
            if t - self.last_dialogue < 10:
                return cmd(t, "dialogue", 0, "release")
            self.last_dialogue = t
            self.answers += 1
            # Press confirm when a dialogue is open. Cancel an unresponsive modal
            # after repeated no-change observations to regain game control.
            cancel = bool(s.get("dialogue") and self.answers > 9 and self.answers % 3 == 1)
            return cmd(
                t, "dialogue", CANCEL if cancel else SUBMIT, "dismiss" if cancel else "confirm"
            )
        if self.pending:
            elapsed = t - self.pending["t"]
            if elapsed > 118 and control(s) and s["room"] == a.index and s["map"] == a.label:
                self.rejected.append(self.pending | dict(ignored=t))
                self.pending = None
            else:
                return cmd(t, "transition", 0, "wait_for_room")
        if not control(s):
            return cmd(t, "held", 0, "blocked")
        if self.first is None:
            self.first = t
        if self.observer:
            intent = self.observer.plan(view(s), t, self.aim)
            if intent:
                return intent
        if a.boss and getattr(self, "boss_logic", None):
            special = self.boss_logic.plan(view(s), t, self.aim)
            if special:
                return special
        finish = bool(a.boss and s["cleared"] and s["enemyCount"] == 0 and s["bossKills"] > 0)
        if a.mid and a.zero is not None and s["cleared"] and s["enemyCount"] == 0:
            plan = self.completion.plan(s, t, self.aim)
        else:
            plan = self.aim.aftermath(s, t) if finish else self.aim.current(s, t, a.mode, a.allowed)
        if plan["code"] == EXIT and plan["task"] == "exit":
            o = plan["object"]
            if (
                not (o["gate"] or (finish and o["category"] == "BossGate"))
                or not o["popup"]
                or not available(o)
            ):
                raise ValueError("door without prompt")
            if a.combat and (not s["cleared"] or a.zero is None):
                raise ValueError("combat not cleared")
            self.pending = dict(
                t=t,
                from_map=s["map"],
                room_before=s["room"],
                before=inv(s),
                category=o["category"],
                zero=a.zero,
                confirmed=self.aim.wave.confirmed,
                kind=a.mode,
                interaction=True,
            )
            a.last_exit = t
        return plan

    def select(self):
        if not self.keys:
            d = self.key()
            self.dec = d
            self.zone.counts[d["task"]] += 1
            self.keys = buttons(d["code"])
            self.distance = self.prev["footX"]
            self.elapsed = 0.0
            if d["task"] == "chapter_response":
                self.keys = self.keys[:1]
            self.history.append((self.t, d["task"], d["nav"]))
        else:
            d = None
        k = self.keys.pop(0)
        guard(k)
        return d, k

    def tick(self, k, s):
        self.t += 1
        t = self.t
        p = self.prev
        self.prev = s
        old = self.zone
        level = self.leg
        if s["frame"] != p["frame"] + 1 or s["unityFrame"] != p["unityFrame"] + 1:
            raise ValueError(
                ("missing frame", t, p["frame"], s["frame"], p["unityFrame"], s["unityFrame"])
            )
        if not safe_state(s):
            raise ValueError("out-of-scope state")
        changed = signature(s) != signature(p)
        pending = self.pending is not None
        trans = bool(pending or changed or not self.active or not usable(s) or not usable(p))
        ready = control(s)
        owned = usable(s)
        if (
            not trans
            and ready
            and not s["blocked"]
            and not p["blocked"]
            and not p.get("dialogue")
            and s["held"] != guard(k)
        ):
            raise ValueError(("wire receipt", t, s["held"], guard(k)))
        if k == EXIT and pending:
            self.pending["accepted"] = s["held"] == 2048
            self.trace("gate", accepted=self.pending["accepted"])
        if not trans:
            event = self.aim.tick(view(p), view(s), t)
            self.elapsed += s["dt"]
            if not self.keys:
                self.aim.speed = (s["footX"] - self.distance) / max(0.001, self.elapsed)
        else:
            event = receipt(p, s, self.aim.seen)
        info = event["ledger"]
        for name, key in (
            ("loss", "damage"),
            ("gain", "heal"),
            ("shield", "shield"),
            ("extra", "overflow"),
        ):
            setattr(self, name, getattr(self, name) + info[key])
        self.delta += abs(info["residual"])
        self.dmg += event["dealt"]
        self.receipts += int(bool(event["dealt"]))
        if (
            info["identity"]
            or info["untied"]
            or info["unmatched"]
            or abs(info["residual"]) > 1.0e-5
        ):
            self.gaps.append(
                dict(
                    t=t,
                    actor=(p["playerId"], s["playerId"]),
                    unmatched=info["unmatched"],
                    residual=info["residual"],
                    untied=info["untied"],
                    transition=trans,
                )
            )
        old.record(event, t)
        arrived = False
        self.latest = s
        if changed or not owned:
            self.active = False
            self.keys = []
        if (
            not self.active
            and owned
            and s["chapter"] in ("Chapter1", "Chapter2")
            and s["room"] != old.index
        ):
            self.enter(s)
            self.trace("entry", map=s["map"], room=s["room"], chapter=s["chapter"])
            arrived = True
        elif self.active:
            self.zone.sense(s, t, self.leg == 1 and not self.practice, self.config)
            self.aim.supply.observe(s, t)
        ok = reply(p, s, k) and not trans
        if ok and len(self.zone.responses) < 2:
            self.zone.responses.append(t)
        event.update(transition=trans, level=level, arrived=arrived, responsive=ok)
        end = None
        if s["outcome"] == "death" or (
            s["hp"] <= 0 and s["playerId"] == self.actor and not pending
        ):
            end = "dead"
        elif s["outcome"]:
            end = "engine_terminal"
        elif s.get("chapter") not in ("Chapter1", "Chapter2", ""):
            end = "unexpected_chapter"
        elif self.foreign is not None:
            if s.get("chapter") == "Chapter2" and ok and self.dec["task"] == "chapter_response":
                self.received = t
                end = "second_control"
            elif t - self.foreign >= self.cap["receipt"]:
                end = "no_next_control"
        elif (
            self.observer
            and self.first is not None
            and t - self.first >= self.cap.get("observation", 2500)
        ):
            end = "isolated_observation_complete"
        elif self.stop_at == "entry" and level == 2 and ok:
            end = "entry_probe_only"
        elif self.stop_at == "first" and level == 3 and ok:
            end = "one_room_probe_only"
        elif self.pending and t - self.pending["t"] >= self.cap["transition"]:
            end = "transition_timeout"
        elif self.aim.finish_started is not None and t - self.aim.finish_started > 3600:
            end = "chapter_gate_timeout"
        elif t >= self.cap["full"]:
            end = "full_timeout"
        elif not self.pending and t - self.zone.start >= self.cap[self.zone.mode]:
            end = self.zone.mode + "_timeout"
        if self.prev.get("dialogue") != p.get("dialogue") or self.prev.get("blocked") != p.get(
            "blocked"
        ):
            self.keys = []
        return event, end

    def summary(self):
        return dict(
            frames=self.t,
            hp=self.prev["hp"],
            loss=self.loss,
            heal=self.gain,
            shield=self.shield,
            overflow=self.extra,
            unresolved=self.delta,
            anomalies=self.gaps,
            damage=self.dmg,
            attributable=self.receipts,
            gates=self.gates,
            changes=self.automated,
            notices=self.notices,
            rejected=self.rejected,
            first_control=self.first,
            second=self.foreign,
            final_response=self.received,
            regions=self.closed + [self.zone.report()],
            purchases=self.purchases + self.aim.supply.outcomes,
        )


def episode(sess, env, t, emit):
    s = env.reset(seed=t["seed"])[1]["state"]
    t.update(
        map=s["map"],
        initial_hp=s["hp"],
        initial_gold=s["gold"],
        first=s["frame"],
        seed_received=s["seed"],
    )
    emit("spawn", state=s)
    run = Director(s, t)
    try:
        while True:
            d, k = run.select()
            if d:
                emit("decision", **d)
            s = sess.call("step", mask=guard(k), frames=1)["state"]
            try:
                event, reason = run.tick(k, s)
            except Exception:
                emit("error", key=k, state=s)
                raise
            emit("frame", key=k, state=s, **event)
            if reason:
                return reason
    finally:
        t.update(run.summary())
