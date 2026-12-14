"""Optional learned contact forecast. Adds no move, actor type or sensor.
The incumbent keeps priority over the model whenever a protected action is active.
"""

from basech import *
from contact_features import predict
from terrain import axis, side, sign


class Reflex:
    def __init__(self):
        home = Path(__file__).resolve().parents[2] / "configs/ch1"
        cfg = home / "forecast.json"
        self.active = cfg.exists()
        self.ready = False
        self.stats = None
        self.last = -1000
        self.held = 0
        self.previous = None
        if self.active:
            spec = read(cfg)
            self.active = spec["enabled"]
            if self.active:
                assert sha(home / "forecast.npz") == spec["model"]
                self.net = dict(np.load(home / "forecast.npz"))
                self.reserve, self.evade, self.anticipate = (
                    spec["reserve"],
                    spec["evade"],
                    spec["anticipate"],
                )
                self.options = spec["actions"]

    def evaluate(self, s, t, d, agent, original, skill):
        if not self.active or d["task"] != "fight" or s["blocked"]:
            return original
        code, why, lead, direct = original
        if t < self.held and s["motionClip"] == "Dash":
            return 0, "hold_learned", 0, True
        if s["motionClip"] == "Dash":
            return original
        immediate, later = predict(s | dict(skill1Ready=skill), self.net)
        d["contact_forecast"] = [round(immediate, 6), round(later, 6)]
        if direct or (why not in ("none", "save_dash") and code != d["base"]):
            return original
        nearest = min(
            (q for q in entities(s) if q["hp"] > 1),
            key=lambda q: abs(q["dx"]) + 0.95 * abs(q["dy"]),
            default=None,
        )
        if not nearest:
            return original
        if (
            self.options.get("evade")
            and immediate >= self.evade
            and s["grounded"]
            and s["dashReady"]
            and t - self.last >= 18
            and s["motionClip"] != "Skill"
        ):
            x = s["footX"]
            g = agent.g
            if g.current and abs(nearest["dy"]) < 2.7:
                options = []
                for direction in (-1, 1):
                    travel = min(2.52, s["rays"][side(direction)] - 0.31)
                    dest = x + direction * travel
                    if travel < 0.66 or not g.current.inside(dest, -0.12):
                        continue
                    loss = g.price(dest, g.current.y, t)
                    if loss > 1.5:
                        continue
                    # The real client can keep the previous facing during the input tick.
                    if s["facing"] != direction and not g.current.inside(
                        x + 2.7 * s["facing"], -0.06
                    ):
                        continue
                    options.append(
                        (
                            loss + abs(dest - nearest["x"]) + 0.5 * (s["facing"] != direction),
                            direction,
                        )
                    )
                if options:
                    direction = min(options)[1]
                    self.last = t
                    self.held = t + 13
                    return (8 if direction > 0 else 7), "learned_guard", lead, True
        imminent = immediate >= self.reserve or later >= self.anticipate
        if imminent and self.options.get("cast") and 12 <= code <= 14:
            if abs(nearest["dx"]) <= 1.62 and abs(nearest["dy"]) <= 1.1:
                return 9 + axis(nearest["dx"], 0.62), "keep_cancellable", lead, False
            return axis(nearest["dx"]), "delay_cast", lead, False
        if (
            self.options.get("save")
            and later >= self.anticipate
            and immediate < self.reserve
            and 6 <= code <= 8
            and d.get("nav") in ("close_dash", "advance", "melee")
        ):
            return (code % 3), "early_reserve", lead, False
        return original
