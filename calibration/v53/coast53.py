"""Preserve the ongoing visible dash for a decision when the outgoing attack would cancel it."""

from threat53 import Driver


class Coast(Driver):
    def __init__(self, nets, arm, ids):
        self.preserve = arm in ("rule_hold", "neural_hold")
        super().__init__(nets, arm.removesuffix("_hold"), ids)

    def act(self, s, raw):
        d = super().act(s, raw)
        vulnerable = bool(raw["mode"] == "Dash" and d["code"] >= 9 and 1 <= d["eta"] <= 5)
        d.update(
            proposed=d["code"], cancel_risk=vulnerable, held=bool(self.preserve and vulnerable)
        )
        if d["held"]:
            self.core.h.last = 0
            d.update(code=0, choice=4, changed=d["original"] != 0)
        return d
