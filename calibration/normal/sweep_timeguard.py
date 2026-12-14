"""Optional 12-dimensional history ablation without modifying the baseline
encoder or changing the recorded data allocated to validation and holdout.
"""

from sweep_guard import SweepGuard, SweepModel
from forecast_guard import load_net
from sweep_space import History
from temporal_hazard import Traces


class TemporalHistory:
    def __init__(self):
        self.base = History()
        self.memory = Traces()

    def encode(self, s, t, foes):
        faces = {q["uid"]: q["face"] for q in foes}
        return [
            (uid, x + self.memory.features(s, t, uid, faces[uid]), tags)
            for uid, x, tags in self.base.encode(s, t, foes)
        ]


class TimeModel(SweepModel):
    def __init__(self, params, metadata):
        super().__init__(params, metadata)
        self.encoder = TemporalHistory()

    def observe(self, old, new, t):
        self.encoder.memory.push(old, new, t)


class TimeGuard(SweepGuard):
    @classmethod
    def installed(cls, name, apply):
        net, data = load_net(name)
        return cls(TimeModel(net, data), apply)
