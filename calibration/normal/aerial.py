"""Apply short-horizon search results to the next sensed transition only."""

from basech import *
from flight import CHOICES, forward, features, control
from terrain import sign, axis, Deck, Link
from control55 import potential


class Transfer:
    def __init__(self, mode):
        self.mode = mode
        self.params = None
        self.call = None
        if mode in ("learn", "simple", "joint", "guard", "burst", "skilled"):
            folder = Path(__file__).resolve().parents[2] / "configs/normal"
            self.cfg = read(folder / "flight01.json")
            assert sha(folder / "flight01.npz") == self.cfg["pick"]["sha"]
            if mode != "simple":
                self.params = dict(np.load(folder / "flight01.npz"))
        self.last = -800
        self.charges = 0
        self.pending = False

    def observe(self, s, t, dash):
        if dash:
            self.last = t - 1
            if self.call:
                self.charges += 1
        if s["grounded"] or s["vy"] > 16:
            self.call = None

    def launch(self, s, t, e, goal, g):
        self.call = None
        if self.mode == "probe" or e.mode not in ("rise", "bridge", "span", "vault"):
            return
        if s["motionClip"] or not s["grounded"] or e.src.kind == 4 or e.dst.kind == 4:
            return
        x, y = s["footX"], s["footY"]
        d = sign(e.target - x)
        dx = e.dst.dx(x)
        h = e.dst.y - y
        if dx < 1.30 or dx > 9.46 or e.dst.span() < 1.18 or not -3.6 < h < 4.66:
            return
        if any(n.kind == 4 and abs(n.y - h - y) < 1 and n.dx(e.target) < 2.0 for n in g.nodes):
            return
        span = e.dst.span()
        room = max(0.2, s["rays"][4] - 0.5 * s["bodyHeight"])
        charges = (1 if t - self.last < 25 else 2) if s["dashReady"] else 0
        actors = entities(s)
        a = min(actors, key=lambda o: abs(o["x"] - e.target) + abs(o["y"] - e.dst.y), default=None)
        foe, lead = -4.5, 119
        if a:
            left = e.dst.edge(-d)
            foe = max(-4.5, min(5.5, (a["x"] - left) * d))
            age, wind = potential(a)
            if 0 < age <= wind:
                lead = min(max(wind - age, 1), 119)
        vec = features(dx, h, span, room, charges, e.dst.kind != 2, foe, lead)
        learned = False
        if self.params:
            v = forward(vec, self.params)
            choice = int(v.argmax())
            estimate = float(v[choice])
            learned = estimate >= self.cfg["threshold"]
        else:
            estimate = None
        if not learned:
            choice = self.cfg["single"]
        self.call = dict(
            t=t,
            choice=choice,
            learned=learned,
            value=estimate,
            feature=vec,
            aim=e.dst.secure(x, 1.08),
            y=e.dst.y,
            d=d,
            source=e.mode,
        )
        self.charges = 0

    def steer(self, s, t):
        q = self.call
        if not q or t - q["t"] < 1 or t - q["t"] > 126:
            return None
        d = q["d"]
        dist = q["aim"] - s["footX"]
        dy = q["y"] - s["footY"]
        if dy > 4.72 or (s["vy"] < -2 and dy > 1.05) or s["motionClip"] not in ("", "Dash"):
            self.call = None
            return None
        direction = axis(dist, 0.148)
        age = t - self.last
        action = control(
            s["vy"],
            dy,
            d * dist,
            s["dashReady"],
            s["airJumpCount"] > 0,
            age,
            self.charges,
            q["choice"],
            s["rays"][4] - 0.5 * s["bodyHeight"],
            s["facing"] * d > 0,
        )
        if action == "boost" and s["rays"][0 if d == 1 else 8] > 1.38:
            return 6 + direction, "fly_boost"
        if action == "double":
            return 3 + direction, "fly_double"
        return direction, "fly_steer"
