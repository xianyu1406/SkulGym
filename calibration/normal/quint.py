"""A single independent active-item slot. Require a visible and unambiguous
display. No swaps, no actions when busy, no assumed effect without real feedback.
"""

from terrain import entities
from valuation import tag
from progress55 import available

# Explicit disjoint set, cross-checked against merchant displays and item descriptions.
# No attempt to identify an unknown drop as a skill or a skull.
KNOWN = {"ManaGolem", "Centauros", "FaceBug", "RavenLord", "Succubus", "Troll"}


def marked(display, objects):
    if not available(display) or display["category"] != "DroppedGear" or tag(display) not in KNOWN:
        return False
    sellers = [
        o
        for o in objects
        if o["category"] == "NpcTalk" and o["active"] and "/QuintessenceMaster/" in o["name"]
    ]
    return any(
        abs(display["x"] - m["x"]) < 1.65 and 0.26 < display["y"] - m["y"] < 1.53 for m in sellers
    )


def free_slot(s):
    return not s.get("hasEssence") and not s.get("essence")


class Invocation:
    def __init__(self):
        self.last = -180
        self.unanswered = 0
        self.expect = None
        self.used = 0
        self.ack = None

    def tick(self, s, t):
        if self.expect is not None:
            if s.get("hasEssence") and s.get("essenceCd", 0) > 0.001:
                self.ack = t
                self.unanswered = 0
                self.used += 1
                self.expect = None
            elif t - self.expect > 40:
                self.expect = None
                self.unanswered += 1

    def apply(self, s, t, plan):
        if (
            not s.get("hasEssence")
            or s.get("essence") not in KNOWN
            or s.get("essenceCd", 1) > 0.0001
            or self.expect is not None
            or t - self.last < 96
            or self.unanswered >= 2
            or s["blocked"]
            or s["dialogue"]
            or not s["grounded"]
            or (s["motionClip"] not in ("", "Idle", "Walk", "Run"))
            or s.get("evasion")
            or plan["task"] not in ("fight", "boss")
            or plan["code"] not in (0, 1, 2, 9, 10, 11, 12, 13, 14)
            or plan.get("impact")
            or 0 < plan.get("eta", 999) <= 16
            or plan.get("defense", "none") not in ("none", "preserve")
            or plan.get("intercept")
            or plan.get("warning")
        ):
            return plan
        targets = [
            q
            for q in entities(s)
            if q["hp"] >= 1
            and q["maxhp"] != 3000
            and not q["immune"]
            and abs(q["dy"]) <= 2.15
            and -0.25 <= s["facing"] * q["dx"] < 5.6
        ]
        if not targets or max(q["hp"] for q in targets) < 104 and len(targets) < 2:
            return plan
        if any(p["eta"] <= 17 for p in plan.get("proactive", ())):
            return plan
        if s["essence"] == "FaceBug" and min(abs(q["dx"]) for q in targets) > 2.67:
            return plan
        if s["essence"] == "Troll" and not any(
            abs(q["dx"]) < 1.65 and abs(q["dy"]) < 1.35 and q["hp"] > 180 for q in targets
        ):
            return plan
        self.last = self.expect = t
        return plan | dict(
            nav="use_quintessence",
            previous=plan["code"],
            code=11024,
            invoked=s["essence"],
            seen_targets=[q["uid"] for q in targets],
        )
