"""Protect the tail of a real dash. A 24-tick locomotion clip is not a
24-tick evasion. The horizontal input preceding the press matters more than
the sprite direction or the horizontal bit sent on the press itself.
"""

from terrain import axis, side, sign


class Continuity:
    def __init__(self):
        self.heading = 0
        self.used = -999
        self.count = 0
        self.in_contact = {}
        self.active = False
        self.protected = False
        self.history = []
        self.dodge_until = -100
        self.previous = None

    def receipt(self, s, t, ev):
        if ev["dash"]:
            self.count = self.count + 1 if t - 1 - self.used <= 24 else 1
            self.used = t - 1
        hx = s["held"] & 3
        if hx in (1, 2):
            self.heading = hx * 2 - 3
        self.protected = bool(s.get("evasion"))
        for row in ev["ledger"]["contacts"]:
            if row["damage"] or row["evaded"] or row["absorbed"]:
                self.in_contact[row["uid"]] = t

    def act(self, s, t, d, a, vote):
        if d["task"] != "fight" or not s["grounded"] or s["blocked"] or not a.g.current:
            return vote
        code, reason, lead, impact = vote
        if s["motionClip"] == "Skill":
            return vote
        if reason in (
            "partial_dash",
            "short_guard",
            "cancel_on_ledge",
            "edge_brake",
            "vertical_guard",
            "escape_on_cooldown",
            "rise_over_charge",
            "rise_over_line",
        ):
            return vote
        # One local plan per decision. Predictions from an attack that has
        # already made contact cannot justify a second charge.
        future = [
            q
            for q in d.get("approaching", ())
            if 0 <= q["eta"] < 17 and self.in_contact.get(q["uid"], -1000) < t - 32
        ]
        age = t - self.used
        facing = self.heading or s["facing"]
        deck = a.g.current
        x = s["footX"]

        def safe(k):
            r = min(2.53, s["rays"][side(k)] - 0.32)
            dest = x + r * k
            return r >= 0.4 and deck.inside(dest, -0.14) and a.g.price(dest, deck.y, t) < 1.55

        if future:
            risk = future[0]
            source = sign(risk["dx"])
            eta = risk["eta"]
            d["facing_prediction"] = dict(
                last=facing,
                sprite=s["facing"],
                age=age,
                charges=self.count,
                evasion=self.protected,
                until=eta,
            )
            if s["motionClip"] == "Dash":
                if self.count == 1 and s["dashReady"] and 8 <= age <= 24:
                    if source != facing and safe(source) and eta >= 5 and age < 21:
                        return axis(source), "turn_during_dash", eta, True
                    if 12 <= age <= 24 and eta <= 7 and age + eta >= 13 and safe(facing):
                        self.dodge_until = t + 13
                        return (
                            6 + axis(source if safe(source) else facing),
                            "bridge_evasion",
                            eta,
                            True,
                        )
                if age < 13 and self.protected and age + eta <= 14 and (code >= 3 or code == 0):
                    return 0, "keep_through_contact", eta, True
                if (
                    age >= 13
                    and not s["dashReady"]
                    and 6 <= eta <= 12
                    and s["rays"][4] > 3.9
                    and deck.inside(x + 1.52 * s["facing"])
                ):
                    return 3, "leave_expired_dash", eta, True
            elif (
                s["dashReady"]
                and s["motionClip"] != "Dash"
                and facing != source
                and 6 <= eta <= 13
                and safe(source)
                and abs(risk["dx"]) > 1.35
                and not any(0 <= q["eta"] <= 5 for q in d.get("proactive", ()))
            ):
                # Enter a toward-input before triggering the sprint. A facing
                # sprite alone did not anticipate the observed movement.
                return axis(source), "line_up_guard", eta, False
        if s["motionClip"] == "Dash" and t < self.dodge_until and age < 13 and self.protected:
            return 0, "preserve_chain", 0, True
        if reason in ("preempt_charge", "preempt_line") and 6 <= code <= 8:
            self.dodge_until = t + 13
        return vote
