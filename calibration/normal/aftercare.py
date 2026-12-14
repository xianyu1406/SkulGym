"""Post-encounter arbitration after the *final* form's native receipt.
The observations stay intact, including transformed-away actors.
"""

from journey import cmd, view, obj, available, entities
from terrain import axis, side, sign
from valuation import tag, market_score, BASE_VALUES
from quint import free_slot, KNOWN


class Recovery:
    def __init__(self):
        self.chest = None
        self.tried = 0
        self.action = -100
        self.held = None
        self.last = -1
        self.best = 1e6
        self.stall = 0
        self.hp = None
        self.picks = None
        self.phase = None
        self.protect = -1
        self.attempts = {}
        self.recovery = -1

    def guard(self, s, t, cert):
        # Keep genuine residual threats live, including projectiles outlasting their owner.
        if s["motionClip"] == "Dash" and t < self.protect:
            return cmd(t, "avoid", 0, "cover_tail")
        pending = []
        for q in s["orbs"]:
            if q["src"] == s["playerId"] or q["src"] in cert.ledger.summons:
                continue
            dx = q["x"] - s["footX"]
            dy = q["y"] - s["footY"] - 0.48
            for wait in range(10):
                if abs(dx + q["vx"] * wait) < 1.55 and abs(dy + q["vy"] * wait) < 1.46:
                    pending.append((wait, dx))
                    break
        if pending:
            w, dx = min(pending)
            if s["dashReady"] and s["motionClip"] != "Dash":
                self.protect = t + 13
                return cmd(t, "avoid", 6 + axis(dx), "pass_late_projectile")
            if s["grounded"] and s["rays"][4] > 3:
                return cmd(t, "avoid", 3, "rise_late_projectile")
            return cmd(t, "avoid", axis(-dx), "exit_projectile")
        return cmd(t, "avoid", 0, "monitor_tail")

    def follow(self, s, t, agent, cert):
        v = view(s)
        offers = [o for o in obj(v) if available(o)]
        agent.travel_only = True

        def nearest(pool):
            return min(pool, key=lambda o: abs(o["dx"]) + abs(o["dy"]) * 1.26)

        chest = [o for o in offers if o["category"] == "BossChest"]
        doors = [o for o in offers if o["category"] in ("BossGate", "Elevator") or o["gate"]]
        for o in offers:
            if (
                o["category"] == "InteractionInvoker"
                and "bossgate" in o["name"].split("/")[-1].lower()
            ):
                doors.append(o | dict(door_proxy=True))
        drops = [o for o in offers if o["category"] == "DroppedGear"]
        vials = [
            o for o in offers if o["category"] == "Potion" and self.attempts.get(o["name"], 0) < 2
        ]
        if self.held:
            stamp, key = self.held
            h = next((o for o in drops if o["name"] == key and o["popup"]), None)
            if (
                h
                and not doors
                and t - stamp < 100
                and s["grounded"]
                and not any(o["popup"] and o != h for o in offers)
            ):
                return cmd(t, "salvage", 98, "hold_unclaimed_reward", object=h, continuous_use=True)
            self.held = None
            self.action = t
            return cmd(t, "settle", 0, "release_reward")
        if t - self.action < 16:
            return cmd(t, "settle", 0, "wait_receipt")
        age = t - self.chest if self.chest is not None else 0
        intent = "spoils"
        focus = None
        if chest:
            focus = nearest(chest)
        elif self.chest is not None and age < 172 and not drops and not vials:
            return cmd(t, "settle", 0, "opening_reward")
        elif vials and s["hp"] < s["maxHp"] and age < 505:
            focus = nearest(vials)
        elif (
            drops
            and self.chest is not None
            and (not doors or age < 560)
            and self.picks == (tuple(s["items"]), s["essence"])
        ):
            can = [o for o in drops if (free_slot(s) if tag(o) in KNOWN else len(s["items"]) < 9)]
            if agent.build and len(s["items"]) == 9:
                for q in drops:
                    item = tag(q)
                    if not agent.build.verified_item(item) or item in agent.menu.refused:
                        continue
                    b = agent.build.offer(item, v)
                    if b["gain"] >= 5 and self.attempts.get(q["name"], 0) == 0:
                        can.append(q | dict(offer=b))
            if can:

                def utility(q):
                    if tag(q) in KNOWN and free_slot(s):
                        return 50
                    if agent.build:
                        return agent.build.offer(tag(q), v)["gain"] - 0.1 * abs(q["dx"])
                    return market_score(q, v, can) - abs(q["dx"]) * 0.1

                focus = max(can, key=utility)
            elif not doors:
                focus = nearest(drops)
                intent = "salvage"
            if focus:
                focus = focus | dict(dy=focus["dy"] - 0.91, y=focus["y"] - 0.91)
        if focus is None and doors:
            intent = "exit"
            focus = nearest([o for o in doors if o["popup"]] or doors)
            nearby = [
                o
                for o in offers
                if o["category"] == "InteractionInvoker"
                and o["popup"]
                and abs(o["x"] - focus["x"]) < 1.05
                and abs(o["y"] - focus["y"]) < 1.1
            ]
            if not focus["popup"] and nearby and focus["category"] in ("BossGate", "Elevator"):
                focus = nearest(nearby) | dict(door_proxy=True)
        if focus is None:
            if t - max(self.last, self.action) > 120 and self.chest is not None:
                self.stall += 1
                self.last = t
                self.recovery = t + 38
            if t < self.recovery:
                return cmd(t, "reassess", axis(s["rays"][0] - s["rays"][8]), "scan_post_battle")
            return cmd(t, "settle", 0, "await_exit_signal")
        dx = focus["dx"]
        dy = focus["dy"]
        key = focus["name"]
        if self.phase != key:
            self.phase = key
            self.last = t
            self.best = 1e6
            self.stall = 0
            self.recovery = -1
        dist = abs(dx) + abs(dy)
        if dist < self.best - 0.27:
            self.best = dist
            self.last = t
        elif t - self.last > 166:
            self.last = t
            self.stall += 1
            self.best = 1e6
            self.recovery = t + 26
            agent.motion.reset_flight()
            agent.g.pending = None
        if focus["popup"] and s["grounded"]:
            self.attempts[key] = self.attempts.get(key, 0) + 1
            if focus["category"] == "BossChest":
                self.chest = t
                self.picks = tuple(s["items"]), s["essence"]
            if intent == "salvage" and self.attempts[key] <= 2:
                self.held = t, key
                return cmd(
                    t, intent, 98, "hold_unclaimed_reward", object=focus, continuous_use=True
                )
            self.action = t
            if intent == "exit":
                agent.finish_started = t
            return cmd(t, intent, 98, "native_prompt", object=focus)
        if intent == "exit" and abs(dx) < 4.6:
            # Some transport platforms present a solid face at foot level.
            # Step onto them before interacting with the actual prompt.
            k = axis(dx, 0.16)
            facing = side(sign(dx))
            if (
                s["grounded"]
                and s["rays"][facing] < max(0.85, abs(dx) - 0.18)
                and s["rays"][4] > 1.93
            ):
                return cmd(t, "approach_reward", 3 + k, "board_transport", object=focus)
            if (
                not s["grounded"]
                and s["vy"] < 2
                and not s["airJumpCount"]
                and s["rays"][facing] < 0.70
                and s["rays"][4] > 1.9
            ):
                return cmd(t, "approach_reward", 3 + k, "rise_to_transport", object=focus)
            if k and t >= self.recovery:
                return cmd(t, "approach_reward", k, "align_transport", object=focus)
        if self.recovery > t:
            return cmd(t, "reassess", axis(-dx) or 1, "realign_prompt", object=focus)
        if abs(dy) <= 1.45 and s["rays"][side(sign(dx))] > min(2.1, abs(dx) - 0.21):
            return cmd(
                t, "approach_reward", axis(dx, 0.08), "approach_" + focus["category"], object=focus
            )
        agent.spoils = focus
        try:
            plan = agent.act(v, t)
            plan["task"] = "approach_reward"
            return plan
        finally:
            agent.spoils = None
