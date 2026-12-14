"""Bounded single-episode director. No resets inside a run. Inputs are pulses.
Continue through confirmed transitions. Only an observed normal ending is a candidate.
"""

from journey import *
from score55 import geometry
from basech import typed
from handoff import Clearing
from quint import Invocation
from duel import Duel
from aftercare import Recovery
from reposition import ReturnStep
import cap_receipt
from counterhit import for_accounting


def settings():
    p = Path(__file__).resolve().parents[2] / "configs/normal/chapter.json"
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

        self.boss_logic = Striker(self.config.get("wide_targets", ("Yggdrasil",)))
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
        self.arrivals = []
        self.sequence = []
        self.final_scene = None
        self.gaps = []
        self.dialog_tick = None
        self.answers = 0
        self.last_dialogue = -50
        self.purchases = []
        self.loss = self.gain = self.shield = self.extra = self.delta = 0.0
        self.swap_received = None
        self.capacity_debit = 0.0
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
        self.cap = self.config["budgets"]
        if s["chapter"] == "Chapter1":
            self.cap = self.cap | {
                k: u for k, u in self.config.get("first_budget", {}).items() if k != "full"
            }
        self.completion = Clearing()
        self.reward_service = Recovery()
        self.duel = Duel(
            self.aim.options.get("duration_guard", False),
            self.aim.options.get("airborne_echo", False),
            self.aim.options.get("late_lift", False),
            self.aim.options.get("low_wave", False),
        )
        self.invoke = Invocation()
        self.reposition = ReturnStep() if self.aim.options.get("reposition") else None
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
        if not self.sequence or self.sequence[-1] != s["chapter"]:
            if s["chapter"] != "Chapter" + str(len(self.sequence) + 1):
                raise ValueError(("unverified chapter order", self.sequence, s["chapter"]))
            self.sequence.append(s["chapter"])
            self.arrivals.append(
                dict(
                    chapter=s["chapter"], entry=self.t, ready=None, hp=s["hp"], inventory=s["items"]
                )
            )
            if not initial:
                self.foreign = self.t
            self.boss_logic = self.boss_logic.__class__(
                self.config.get("wide_targets", ("Yggdrasil",))
            )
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
        self.closed.append(self.zone.report() | dict(exchanges=list(self.aim.menu.history)))
        self.purchases.extend(self.aim.supply.outcomes)

    def trace(self, name, **props):
        self.notices.append(dict(t=self.t, event=name, **props))

    def key(self):
        s = self.prev
        t = self.t
        a = self.zone
        if self.aim.build:
            transaction = self.aim.menu.control(s, t, cmd)
            if transaction:
                return transaction
        if self.foreign is not None:
            # Require an acknowledged input before resuming control in the new scene.
            if control(s):
                k = 1 if s["rays"][8] > s["rays"][0] else 2
                return cmd(t, "chapter_response", k, "response_only")
            return cmd(t, "chapter_response", 0, "waiting_control")
        if not self.active:
            return cmd(t, "transition", 0, "no_character")
        if self.pending and self.pending.get("story") and s["blocked"]:
            self.pending["last_story_tick"] = t
        if self.aim.finish_started is not None and not s["blocked"] and not s["dialogue"]:
            if (
                a.encounter.end
                and control(s)
                and t - (self.pending or {}).get("last_story_tick", self.aim.finish_started) > 146
            ):
                self.aim.finish_started = None
            else:
                return cmd(t, "transition", 0, "await_chapter")
        if self.dialog_tick is not None and not s.get("dialogue"):
            self.dialog_tick = None
            self.answers = 0
        if s.get("dialogue") or (
            s["blocked"]
            and (not self.pending or self.pending.get("story"))
            and t - a.start > 45
            and not s.get("outcome")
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
        cert = a.encounter
        if cert.end and not cert.threat:
            if cert.flyby:
                return self.reward_service.guard(s, t, cert)
            if not cert.authorized(s):
                return cmd(t, "settle", 0, "await_native_reward")
            finish = True
            plan = self.reward_service.follow(s, t, self.aim, cert)
        else:
            plan = None
        if plan is None and a.boss and getattr(self, "boss_logic", None):
            special = self.duel.plan(view(s), t, self.aim) or self.boss_logic.plan(
                view(s), t, self.aim
            )
            if special:
                return special
        if plan is None:
            finish = bool(
                a.boss
                and not cert.enabled
                and s["cleared"]
                and s["enemyCount"] == 0
                and s["bossKills"] > 0
            )
            if a.mid and a.zero is not None and s["cleared"] and s["enemyCount"] == 0:
                plan = self.completion.plan(s, t, self.aim)
            else:
                plan = (
                    self.aim.aftermath(s, t)
                    if finish
                    else self.aim.current(s, t, a.mode, a.allowed)
                )
        if plan["code"] == EXIT and plan["task"] == "exit":
            o = plan["object"]
            if (
                not (
                    o["gate"]
                    or finish
                    and (o["category"] in ("BossGate", "Elevator") or o.get("door_proxy"))
                )
                or not o["popup"]
                or not available(o)
            ):
                raise ValueError("door without prompt")
            proof = self.aim.wave
            passive = (
                proof.props_at is not None
                and proof.ignored
                and proof.props
                and self.aim.claimed
                and proof.props <= set(s["enemyIds"]) <= (proof.props | proof.fixture_ids)
                and s["enemyCount"] == len(set(s["enemyIds"]))
            )
            devices = bool(
                proof.device_clear is not None
                and proof.confirmed is not None
                and s["cleared"]
                and proof.devices & set(s["enemyIds"])
                and set(s["enemyIds"]) <= proof.devices | proof.fixture_ids
                and len(s["enemyIds"]) == s["enemyCount"]
                and not proof.fixture_ids & proof.hostile
                and a.killed
            )
            if (
                a.combat
                and not devices
                and not cert.authorized(s)
                and (not s["cleared"] or (a.zero is None and not passive))
            ):
                raise ValueError("combat not cleared")
            self.pending = dict(
                t=t,
                from_map=s["map"],
                room_before=s["room"],
                before=inv(s),
                category=o["category"],
                zero=a.zero,
                static_ids=sorted(proof.props) if passive else [],
                device_ids=sorted(proof.devices & set(s["enemyIds"])) if devices else [],
                confirmed=self.aim.wave.confirmed,
                kind=a.mode,
                interaction=True,
                story=bool(
                    cert.authorized(s) and (o.get("door_proxy") or o["category"] == "Elevator")
                ),
            )
            a.last_exit = t
        return plan

    def select(self):
        if not self.keys:
            d = self.key()
            if self.reposition and self.zone.mid and d["task"] == "fight":
                d = self.reposition.request(view(self.prev), self.t, d, self.aim.g)
            if self.aim.options.get("quint") and d["task"] in ("fight", "boss"):
                d = self.invoke.apply(view(self.prev), self.t, d)
            if self.aim.build:
                self.aim.menu.propose(self.prev, self.t, d, self.aim.build)
            self.dec = d
            self.zone.counts[d["task"]] += 1
            self.keys = buttons(d["code"])
            if d.get("continuous_use"):
                if (
                    d["task"] != "salvage"
                    or not (
                        self.zone.mid
                        or self.zone.combat
                        and self.aim.claimed == "Chest"
                        or self.zone.encounter.authorized(self.prev)
                    )
                    or d["code"] != 98
                    or not (self.prev["cleared"] or self.zone.encounter.authorized(self.prev))
                ):
                    raise ValueError("unexpected held interaction")
                self.keys = [98]
            if d.get("interval") == 2 and d["task"] == "boss":
                self.keys = self.keys[:2]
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
        ledger_view, joined = for_accounting(s)
        if not trans:
            event = self.aim.tick(view(p), view(ledger_view), t)
            self.elapsed += s["dt"]
            if not self.keys:
                self.aim.speed = (s["footX"] - self.distance) / max(0.001, self.elapsed)
        else:
            event = receipt(p, ledger_view, self.aim.seen)
        if joined:
            event["nested_receipt"] = joined
        if not trans:
            if self.reposition and old.mid:
                self.reposition.sense(view(s))
            if cap_receipt.applied(self.aim.menu, p, s, t):
                self.swap_received = t
            self.capacity_debit += cap_receipt.split(p, s, event, t, self.swap_received)
            enc = old.encounter
            previous = enc.phase
            enc.update(p, s, t, event)
            if self.aim.build:
                self.aim.build.update(s, event)
                self.aim.build.observe_sale(p, s)
            if self.duel.calibrated and enc.first and enc.first["at"] == t:
                q = next((v for v in entities(p) if v["uid"] == enc.first["id"]), None)
                if q:
                    self.duel.discharge = (t + 26, q["x"], q["uid"])
            if enc.end and previous != enc.phase:
                self.keys = []
                self.duel.retire(enc.retired)
                self.aim.focus = None
                self.aim.motion.reset_flight()
                self.trace("encounter", stage=enc.phase, boss=enc.end["id"], legacy=enc.retired)
                if enc.threat:
                    self.aim.finish_started = None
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
        self.invoke.tick(s, t)
        old.record(event, t)
        arrived = False
        self.latest = s
        if changed or not owned:
            self.active = False
            self.keys = []
        if (
            not self.active
            and owned
            and s["chapter"] in self.config["allowed"]
            and s["room"] != old.index
        ):
            self.enter(s)
            self.trace("entry", map=s["map"], room=s["room"], chapter=s["chapter"])
            arrived = True
        elif self.active:
            self.zone.sense(s, t, self.leg == 1 and not self.practice, self.config)
            self.aim.supply.observe(s, t)
        ok = reply(p, s, k) and not trans
        if ok and len(self.sequence) == 1 and self.arrivals[0]["ready"] is None:
            self.arrivals[0].update(ready=t, key=k, delta=s["footX"] - p["footX"])
        if ok and len(self.zone.responses) < 2:
            self.zone.responses.append(t)
        event.update(transition=trans, level=level, arrived=arrived, responsive=ok)
        end = None
        if s["outcome"] == "death" or (
            s["hp"] <= 0 and s["playerId"] == self.actor and not pending
        ):
            end = "dead"
        elif s["outcome"]:
            self.final_scene = dict(
                t=t,
                outcome=s["outcome"],
                chapter=s["chapter"],
                hp=s["hp"],
                bossKills=s["bossKills"],
            )
            end = "ending_candidate" if s["outcome"] == "victory" else "engine_terminal"
        elif s.get("chapter") and s["chapter"] not in self.config["allowed"]:
            end = "unexpected_chapter"
        elif self.foreign is not None:
            if ok and self.dec["task"] == "chapter_response":
                self.received = t
                self.arrivals[-1].update(ready=t, key=k, delta=s["footX"] - p["footX"])
                self.foreign = None
                self.keys = []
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
        elif (
            self.pending
            and not self.pending.get("story")
            and t - self.pending["t"] >= self.cap["transition"]
        ):
            end = "transition_timeout"
        elif (
            self.aim.finish_started is not None
            and t - self.aim.finish_started > self.cap["chapter_transition"]
        ):
            end = "chapter_gate_timeout"
        elif self.aim.menu.stalled:
            end = "unresolved_inventory_menu"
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
            capacity_debit=self.capacity_debit,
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
            chapters=self.sequence,
            arrivals=self.arrivals,
            ending=self.final_scene,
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
    from perf_meter import Profile, perf_counter_ns

    monitor = Profile()
    try:
        while True:
            start = perf_counter_ns()
            d, k = run.select()
            after = perf_counter_ns()
            monitor.control_ns += after - start
            if d:
                emit("decision", **d)
            before = perf_counter_ns()
            monitor.save_ns += before - after
            s = sess.call("step", mask=guard(k), frames=1)["state"]
            start = perf_counter_ns()
            monitor.rpc.append(start - before)
            try:
                event, reason = run.tick(k, s)
            except Exception:
                emit("error", key=k, state=s)
                raise
            after = perf_counter_ns()
            monitor.control_ns += after - start
            emit("frame", key=k, state=s, **event)
            monitor.save_ns += perf_counter_ns() - after
            if reason:
                return reason
    finally:
        t.update(run.summary())
        t["performance"] = monitor.seal()
