"""Motion estimates for observed moving hazards and illuminated columns.
Substitute only inputs with a measured landing. Unknown sprites are not safe.
"""

from terrain import axis, side, sign
from disc_path import forecast_y


def project(mark):
    owner, _, name = mark["label"].partition("/")
    w = mark["right"] - mark["left"]
    h = mark["top"] - mark["bottom"]
    if owner == "Body" and name.startswith("EnergyBomb_") and 4.25 < w < 5.06 and abs(w - h) < 0.1:
        return "energy", None
    if (
        owner == "LaserFlowerLaserHead"
        and name.startswith("End_")
        and 2.3 < w < 2.7
        and 3.1 < h < 13
    ):
        return "column", None


class MovingField:
    def __init__(self):
        self.objects = {}
        self.keep = -1
        self.rose = -50
        self.leave = None

    def observe(self, s, t):
        scan = s.get("scene_surfaces") or {}
        if scan.get("available"):
            for q in scan["marks"]:
                kind = q["role"]
                if kind not in ("energy", "column"):
                    continue
                uid = q["id"]
                x = (q["left"] + q["right"]) / 2
                y = (q["bottom"] + q["top"]) / 2
                old = self.objects.get(uid)
                v = 0.0
                if (
                    old
                    and old["kind"] == kind
                    and abs(y - old["y"]) < 0.16
                    and 1 <= t - old["t"] <= 12
                ):
                    raw = (x - old["x"]) / (t - old["t"])
                    if abs(raw) < 0.084:
                        v = raw
                self.objects[uid] = dict(
                    kind=kind, x=x, y=y, t=t, v=v, low=q["bottom"], high=q["top"]
                )
        self.objects = {u: q for u, q in self.objects.items() if t - q["t"] <= 8}

    def warnings(self, s, t, code):
        x = s["footX"]
        y = s["footY"]
        step = s["vx"] / 60 if s["motionClip"] else 0.0
        if not s["motionClip"] and 0 < code < 6 and code % 3:
            step = sign(code % 3 - 1.5) * max(0.083, abs(s["vx"]) / 60)
        alerts = []
        for uid, q in self.objects.items():
            gap = q["x"] - x + (t - q["t"]) * q["v"]
            if abs(gap) > 4.2:
                continue
            column = q["kind"] == "column"
            for j in range(17):
                dx = gap + (q["v"] - step) * j
                if abs(dx) > (0.53 if column else 1.51):
                    continue
                py = y + forecast_y(s, j, 3 <= code <= 5, 0)
                if column:
                    if py + 0.87 < q["low"] + 1.91 or py > q["high"] - 0.11:
                        continue
                elif abs(py + 0.45 - q["y"]) > 1.65:
                    continue
                alerts.append(
                    dict(
                        uid=uid, kind=q["kind"], dx=round(gap, 2), eta=j, velocity=round(q["v"], 4)
                    )
                )
                break
        return sorted(alerts, key=lambda v: v["eta"])

    def choose(self, s, t, d, a, prior):
        key, why, eta, urgent = prior
        if (
            key >= 96
            or s["blocked"]
            or s["motionClip"] == "Skill"
            or d.get("committed_drop")
            or d.get("spring_transfer")
            or d.get("crossing")
        ):
            return
        if t < self.keep and s["motionClip"] == "Dash" and a.stride.protected:
            return 0, "continue_protection", 0, True
        if not self.objects or (urgent and 3 <= key <= 8):
            return
        signals = self.warnings(s, t, key)
        if not signals:
            return
        q = signals[0]
        lead = q["eta"]
        if urgent and 0 < eta <= lead:
            return
        x = s["footX"]
        y = s["footY"]
        d["mobile_field"] = dict(alert=q, old=key)
        heading = a.stride.heading or s["facing"]
        running = s["motionClip"] == "Dash"
        age = t - a.stride.used
        if running and age + lead <= 12 and a.stride.protected:
            return 0, "pass_hazard", lead, True

        def safe(k, dist):
            if s["rays"][side(k)] < dist + 0.32:
                return False
            end = x + k * dist
            floors = [
                p
                for p in a.g.nodes
                if p.kind in (1, 2) and p.inside(end, -0.2) and -0.28 <= y - p.y <= 3.02
            ]
            if not floors:
                return False
            if any(p.kind == 4 and p.dx(end) < 0.4 and abs(y - p.y) < 1.2 for p in a.g.nodes):
                return False
            for ob in self.objects.values():
                if (
                    ob["kind"] == "energy"
                    and abs(ob["y"] - y - 0.45) < 1.67
                    and abs(ob["x"] + ob["v"] * 16 - end) < 1.52
                ):
                    return False
                if (
                    ob["kind"] == "column"
                    and ob["low"] + 1.12 < y < ob["high"]
                    and abs(ob["x"] - end) < 0.58
                ):
                    return False
            return True

        if lead <= 5 and s["dashReady"] and (not running or age >= 12) and safe(heading, 2.63):
            self.keep = t + 13
            return 6 + axis(heading), "cross_" + q["kind"], lead, True
        if running:
            return
        if q["kind"] == "energy":
            if (
                6 <= lead <= 16
                and s["grounded"]
                and s["rays"][4] > 3.0
                and t - self.rose > 32
                and not s["dashReady"]
            ):
                self.rose = t
                return 3 + axis(key % 3 - 1.5 if key % 3 else 0), "rise_over_orb", lead, True
            if lead <= 9 and key in (12, 13, 14):
                return key % 3, "delay_orb_throw", lead, False
        if q["kind"] == "column" and abs(q["dx"]) < 0.82 and s["grounded"]:
            for k in (-sign(q["dx"]), sign(q["dx"])):
                if safe(k, 0.94):
                    return axis(k), "clear_column", lead, True
