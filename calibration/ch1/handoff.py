"""After an observed adventurer kill, seek services and the visible exit/reward area."""

from journey import cmd, view, available, obj
from terrain import sign, axis, side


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
        stock = [a for a in eligible if a["category"] == "DroppedGear"]
        doors = [a for a in eligible if a["gate"]]
        marks = [a for a in here if a["gate"]]

        def near(offers):
            return min(offers, key=lambda a: abs(a["dx"]) + 0.7 * abs(a["dy"]))

        elapsed = t - self.first
        # Acknowledgement is not collection. A persistent corpse prompt in
        # the absence of a potion may still offer a further normal search.
        if remains and not vial and not stock and not doors and self.attempts < 5 and elapsed < 146:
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
        if self.corpse is not None and not vial and elapsed < 164:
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
        if stock and self.bag == s["items"] and not doors and len(s["items"]) < 9:
            known = [
                q
                for q in stock
                if len(q["name"].split("/")) > 2 and q["name"].split("/")[1] in owner.catalogue
            ]
            order = sorted(stock, key=lambda q: q["x"])
            if known:
                target = near(known)
            elif len(order) == 3 and max(q["y"] for q in stock) - min(q["y"] for q in stock) < 0.44:
                # This is a relative row selection among currently displayed
                # choices, never a stored position. Do not use the skull slot.
                target = order[-1]
            else:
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
                clear < min(1.75, abs(dx) - 0.18) or dy > 1.63 and abs(dx) < 2.2 and task != "gear"
            ) and t - self.last_use > 9:
                k += 3
            elif abs(dx) > 4.0 and s["dashReady"] and clear > 3.62 and s["facing"] == d:
                k += 6
        elif (
            s["airJumpCount"] == 0
            and s["vy"] < 2.4
            and dy > 1.0
            and (clear < 0.65 or abs(dx) < 2.75)
            and task != "gear"
        ):
            k += 3
        return cmd(t, task, k, "advance_service", object=o)
