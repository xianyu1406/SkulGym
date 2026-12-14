"""Resolve an exposed item choice before proceeding. The native gate's
active flag alone is not permission to leave an unresolved reward."""

from valuation import market_score, tag, BASE_VALUES
from progress55 import available
from basech import obj


class Resolve:
    def __init__(self):
        self.display = None
        self.start = None
        self.claimed = None
        self.finished = -1
        self.count = 0
        self.before = None
        self.pin = None

    def choose(self, s, t, owner, base):
        if (
            owner.claimed != "Chest"
            or owner.picked
            or not s["cleared"]
            or owner.wave.confirmed is None
        ):
            return base
        if t - self.finished < 12:
            return "opening", None
        items = [a for a in obj(s) if a["category"] == "DroppedGear" and available(a)]
        if not items or len(items) > 3:
            return base
        if not any(a["gate"] for a in obj(s)):
            return base
        if len(items) > 1 and max(a["y"] for a in items) - min(a["y"] for a in items) > 0.38:
            return base
        if len(s["items"]) < 7 and not getattr(owner, "build", None):
            return base
        if self.count >= 3 and len(s["items"]) < 9:
            return base
        if self.count >= 5:
            return base
        if owner.claim_tick is None or t - owner.claim_tick < 85:
            return base
        if any(a["gate"] and available(a) and a["popup"] for a in obj(s)) and base[0] == "exit":
            return base
        self.display = items
        if self.pin:
            match = next((a for a in items if a["name"] == self.pin), None)
            if match:
                return "gear", match
        if getattr(owner, "build", None):
            instant, market = owner.price_context
            assert instant == t and s["hp"] == market["hp"] and s["items"] == market["items"]
            selected = max(
                items, key=lambda a: owner.build.offer(tag(a), market)["gain"] - 0.08 * abs(a["dx"])
            )
        else:
            selected = max(items, key=lambda a: market_score(a, s, items) - 0.08 * abs(a["dx"]))
        self.pin = selected["name"]
        return "gear", selected

    def operate(self, s, t, owner, plan, cmd):
        if self.start is not None:
            obj0 = next(
                (
                    a
                    for a in obj(s)
                    if a["name"] == self.claimed
                    and a["category"] == "DroppedGear"
                    and a["popup"]
                    and available(a)
                ),
                None,
            )
            if (
                obj0
                and s["cleared"]
                and s["grounded"]
                and t - self.start <= 94
                and self.before == s["items"]
                and not any(a["popup"] and a["name"] != self.claimed for a in obj(s))
            ):
                return cmd(t, "salvage", 98, "hold_chest_item", object=obj0, continuous_use=True)
            self.start = None
            self.finished = t
            return cmd(t, "settle", 0, "release_chest")
        if (
            not plan
            or plan["task"] != "gear"
            or plan["code"] != 98
            or not self.display
            or owner.claimed != "Chest"
        ):
            return plan
        focus = plan.get("object") or {}
        if (
            focus.get("name") != self.pin
            or not focus["popup"]
            or not available(focus)
            or not s["grounded"]
        ):
            return plan
        slots = len(s["items"])
        price = market_score(focus, s, self.display)
        if getattr(owner, "build", None) and tag(focus) in BASE_VALUES:
            proposal = owner.build.offer(tag(focus), s)
            plan["valuation"] = proposal
            if slots == 9 and proposal["gain"] >= 5 and tag(focus) not in owner.menu.refused:
                return plan
            if slots < 9:
                price = proposal["gain"]
        if slots >= 9 or (slots >= 7 and self.count == 0 and price < (22 if slots >= 8 else 10)):
            if any(a["name"] != focus["name"] and a["popup"] for a in obj(s)):
                return cmd(t, "gear", 1 if focus["dx"] < 0 else 2, "isolate_reward", object=focus)
            self.start = t
            self.claimed = focus["name"]
            self.before = list(s["items"])
            self.count += 1
            return cmd(t, "salvage", 98, "hold_chest_item", object=focus, continuous_use=True)
        return plan
