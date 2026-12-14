"""After an observed adventurer kill, seek services and the visible exit/reward area."""

from journey import cmd, view, available, obj
from terrain import sign, axis, side
from valuation import tag, market_score
from quint import KNOWN, free_slot


class Clearing:
    def __init__(self):
        self.first = None
        self.corpse = None
        self.last_attempt = -999
        self.attempts = 0
        self.tried = {}
        self.intent = None
        self.last_use = -999
        self.gold = None
        self.ready = None
        self.stopped = set()
        self.anchor = None
        self.drop = None
        self.bag = None
        self.start_heal = None
        self.get = None
        self.gate_blacklist = {}
        self.pressed_since = None
        self.confirm_target = None
        self.hold_stop = -1
        self.dismantle_attempts = 0
        self.block_skip = -1
        self.corpse_visits = {}

    def plan(self, s, t, owner):
        if self.first is None:
            self.first = t
            self.gold = s["gold"]
            self.bag = s["items"]
            self.start_heal = s["hp"]
        obs = view(s)
        here = list(obj(obs))
        eligible = [a for a in here if available(a)]
        remains = [a for a in eligible if a["category"] == "AdventurerGearReward"]
        vial = [a for a in eligible if a["category"] in ("PurchasablePotion", "Potion")]
        dropped = [a for a in eligible if a["category"] == "DroppedGear"]
        # Keep only a coherent choice display, even when an unrelated
        # corpse has also produced an optional drop elsewhere.
        groups = [
            [q for q in dropped if abs(q["y"] - v["y"]) < 0.41 and abs(q["x"] - v["x"]) < 3.7]
            for v in dropped
        ]
        stock = next(
            (
                rack
                for rack in groups
                if len(rack) == 3 and max(q["x"] for q in rack) - min(q["x"] for q in rack) < 4.15
            ),
            [],
        )
        doors = [a for a in eligible if a["gate"]]
        marks = [a for a in here if a["gate"]]

        def near(offers):
            return min(offers, key=lambda a: abs(a["dx"]) + 0.7 * abs(a["dy"]))

        elapsed = t - self.first
        priority = bool(getattr(owner, "options", {}).get("early_service") and marks)
        # If an unchanged search prompt remains visible, further discrete
        # taps have not produced a receipt. Walk toward the observed service
        # area while watching for a potion, a chest, or a new interaction.
        waiting = priority and self.corpse is not None and t - self.last_attempt >= 12
        # Acknowledgement is not collection. A persistent corpse prompt in
        # the absence of a potion may still offer a further normal search.
        if (
            remains
            and not waiting
            and not vial
            and not stock
            and not doors
            and self.attempts < 5
            and elapsed < 146
        ):
            o = near(remains)
            if o["popup"] and s["grounded"]:
                if t - self.last_attempt < 12:
                    return cmd(t, "opening", 0, "release")
                self.corpse = t
                self.attempts += 1
                self.last_attempt = t
                return cmd(t, "reward", 98, "inspect_drop", object=o)
            if abs(o["dx"]) < 7:
                return self.travel(s, t, o, "reward")
        if (
            self.corpse is not None
            and not vial
            and not waiting
            and elapsed < 164
            and not doors
            and not stock
        ):
            return cmd(t, "opening", 0, "loot_settle")
        if (
            vial
            and s["hp"] <= s["maxHp"] * 0.96
            and (s["gold"] > 0 or vial[0]["category"] == "Potion")
            and elapsed < 385
            and not self.tried.get("potion")
        ):
            o = near(vial)
            if (
                o["popup"]
                and s["grounded"]
                or abs(o["dx"]) < 0.27
                and abs(o["dy"]) < 1
                and s["grounded"]
                and not any(q["popup"] for q in eligible)
            ):
                self.tried["potion"] = t
                self.last_use = t
                return cmd(t, "potion", 98, "potion", object=o)
            return self.travel(s, t, o, "potion")
        if t - self.last_use < 20:
            return cmd(t, "settle", 0, "receipt")
        if self.pressed_since is not None:
            focus = next(
                (o for o in stock if o["name"] == self.confirm_target and o["popup"]), None
            )
            # Continue only at the original item reward. Never hold on an NPC,
            # other skill, skull, vendor, or an equipped inventory item.
            if (
                not doors
                and not s["enemyCount"]
                and s["cleared"]
                and not s["blocked"]
                and focus
                and s["grounded"]
                and t - self.pressed_since <= 94
                and self.bag == s["items"]
            ):
                return cmd(t, "salvage", 98, "hold_reward", object=focus, continuous_use=True)
            self.pressed_since = None
            self.last_use = t
            return cmd(t, "settle", 0, "release_reward")
        if stock and self.bag == s["items"] and not doors:
            known = [
                q
                for q in stock
                if len(q["name"].split("/")) > 2 and q["name"].split("/")[1] in owner.catalogue
            ]
            order = sorted(stock, key=lambda q: q["x"])
            if known:
                target = max(known, key=lambda z: market_score(z, s, stock))
            elif len(order) == 3 and max(q["y"] for q in stock) - min(q["y"] for q in stock) < 0.44:
                # This is a relative row selection among currently displayed
                # choices, never a stored position. Do not use the skull slot.
                target = order[-1]
            else:
                target = None
            offer = None
            if (
                target
                and len(s["items"]) >= 9
                and priority
                and getattr(owner, "build", None)
                and tag(target) in owner.catalogue
                and tag(target) not in owner.menu.refused
            ):
                from valuation import BASE_VALUES

                if tag(target) in BASE_VALUES:
                    evaluation = owner.build.offer(tag(target), s)
                    if evaluation["gain"] >= 7:
                        offer = evaluation
            if offer:
                target = target | dict(offer=offer)
            elif target and len(s["items"]) >= 9:
                # Prefer a positively identified empty secondary slot before
                # interacting with an item that cannot be equipped directly.
                alternate = [a for a in stock if tag(a) in KNOWN and free_slot(s)]
                if alternate:
                    target = near(alternate)
                elif self.dismantle_attempts < 2 and len(order) == 3 and target == order[-1]:
                    if not target["popup"] or not s["grounded"]:
                        return self.travel(s, t, target, "salvage")
                    if any(q["popup"] and q["name"] != target["name"] for q in eligible):
                        return cmd(t, "salvage", axis(target["dx"]), "align_reward", object=target)
                    self.dismantle_attempts += 1
                    self.pressed_since = t
                    self.confirm_target = target["name"]
                    return cmd(t, "salvage", 98, "hold_reward", object=target, continuous_use=True)
                elif target != order[-1]:
                    target = None
            if target:
                if target["popup"] and s["grounded"]:
                    self.last_use = t
                    self.drop = target["name"]
                    return cmd(t, "gear", 98, "take_equipment", object=target)
                return self.travel(s, t, target, "gear")
        if doors:
            permitted = [
                q for q in doors if self.gate_blacklist.get(round(q["x"], 1), -1) < t
            ] or doors
            o = near(permitted)
            if o["popup"] and s["grounded"]:
                self.last_use = t
                return cmd(t, "exit", 98, "exit", object=o)
            if abs(o["dx"]) < 0.45 and abs(o["dy"]) < 1.25 and not o["popup"] and len(doors) > 1:
                self.gate_blacklist[round(o["x"], 1)] = t + 235
            return self.travel(s, t, o, "exit")
        if marks:
            x = sum(o["dx"] for o in marks) / len(marks)
            y = sum(o["dy"] for o in marks) / len(marks)
            return self.travel(s, t, dict(dx=x, dy=y), "explore")
        return cmd(t, "follow", 0, "no_observed_exit")

    def travel(self, s, t, o, task):
        dx = o["dx"]
        dy = o["dy"]
        d = sign(dx)
        k = axis(dx, 0.12)
        clear = s["rays"][side(d)]
        if s["grounded"] and s["motionClip"] != "Dash":
            if (
                clear < min(1.75, abs(dx) - 0.18)
                or dy > 1.63
                and abs(dx) < 2.2
                and task not in ("gear", "salvage")
            ) and t - self.last_use > 9:
                k += 3
            elif abs(dx) > 4.0 and s["dashReady"] and clear > 3.62 and s["facing"] == d:
                k += 6
        elif (
            s["airJumpCount"] == 0
            and s["vy"] < 2.4
            and dy > 1.0
            and (clear < 0.65 or abs(dx) < 2.75)
            and task not in ("gear", "salvage")
        ):
            k += 3
        return cmd(t, task, k, "advance_service", object=o)
