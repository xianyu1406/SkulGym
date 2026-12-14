from coast53 import Coast


class Bounded(Coast):
    """Same primary V5.3 veto, with a hard one-window bound on consecutive holds."""

    def __init__(self, nets, arm, ids):
        super().__init__(nets, arm, ids)
        self.previous_hold = False

    def act(self, s, raw):
        vote = super().act(s, raw)
        blocked = self.previous_hold and vote["held"]
        if blocked:
            vote.update(
                held=False, code=vote["proposed"], changed=vote["proposed"] != vote["original"]
            )
            self.core.h.last = vote["code"]
        self.previous_hold = vote["held"]
        return vote | dict(hold_cap=blocked)
