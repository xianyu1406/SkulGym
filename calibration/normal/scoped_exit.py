"""Capability gate for high, occluded exits.
A wall-probe is helpful only if no ordinary two-jump ascent reaches the goal height.
"""

from ascent import Ascent


class VerticalTransfer(Ascent):
    def guide(self, s, t, d, a, o):
        if o and not self.flight:
            # Open approach, reachable step, and low wall are left to the
            # ordinary graph. Compare relative heights at the current foot.
            h = o["dy"]
            if h <= 4.72 or abs(o["dx"]) > h + 2.1:
                return
        return super().guide(s, t, d, a, o)
