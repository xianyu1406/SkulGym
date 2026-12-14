"""Use projected position through the end of a dash for lingering projectiles.
A slowly moving hit volume can deal damage again after immunity wears off.
Runtime uses the observed shot velocity and the player's measured supported area.
"""

import math
from terrain import sign, axis, side, entities
from gap import CURVE

# A second contact by the same measured projectile id was possible after
# 18 frames. The visible sensor reported no width; fit from matched samples.
ENVELOPES = {
    "GoldmaneLowClassWizardBigProjectile": (1.55, 18),
    "AdventurerThieBigShuriken": (1.18, 6),
}
ADVANCE = [sum(CURVE[:t]) + max(0, t - 24) / 12 for t in range(49)]


def detect(s, seen):
    x = s["footX"]
    y = s["footY"] + s["bodyHeight"] * 0.5
    for p in s.get("orbs", ()):
        if p["src"] == s["playerId"] or p["src"] not in seen:
            continue
        known = ENVELOPES.get(p["name"].split("(")[0])
        if not known:
            continue
        dx, dy = p["x"] - x, p["y"] - y
        if abs(dx) > 7.6 or abs(dy) > 5:
            continue
        yield (p["id"], dx, dy, p["vx"], p["vy"], *known)


def score(shots, x, y, post, immune, last_contact, t):
    total = 0.0
    earliest = 99
    clear = 8.0
    for uid, dx, dy, u, v, radius, period in shots:
        next_active = max(1, last_contact.get(uid, -99) + period - t)
        sep = 9.0
        hits = 0
        for j in range(1, 38, 2):
            dist = math.hypot(dx + u * j - x[j], dy + v * j - y[j])
            if j <= immune or j < next_active:
                continue
            sep = min(sep, dist - radius)
            if dist > radius + 0.08:
                continue
            hits += 1
            next_active = j + period - 1
            earliest = min(earliest, j)
            total += 1.15 - 0.009 * j
        total += 0.09 * max(0, 0.35 - sep)
        clear = min(clear, sep)
    return total, earliest, clear


class PersistentShot:
    def __init__(self):
        self.last = {}
        self.ordered = -999
        self.active = None
        self.facing = 0
        self.history = set()

    def tick(self, s, t, ev):
        for q in ev["ledger"]["contacts"]:
            if q["shot"] and (q["absorbed"] or q["evaded"] or q["damage"]):
                self.last[q["shot"]] = t
        if s["grounded"]:
            self.active = None

    def choose(self, s, t, d, a, vote, mid=False):
        if d["task"] != "fight" or s["blocked"] or not s["orbs"]:
            return vote
        balls = list(detect(s, a.seen))
        if not balls:
            return vote
        code, reason, lead, impact = vote
        if (
            impact
            or reason
            in ("partial_dash", "evade", "edge_brake", "complete_evasion", "through_impact")
            or s["motionClip"] in ("Dash", "Skill")
            or a.stride.protected
            or t - self.ordered < 6
        ):
            return vote
        g = a.g
        p = g.current if s["grounded"] else None
        air = not s["grounded"]
        if not p and not air:
            return vote
        x0 = s["footX"]
        y0 = s["footY"]
        if air:
            if s["airJumpCount"] or s["vy"] > 4 or s["vy"] < -14 or not self.active:
                return vote
            p = self.active
            if not p.inside(x0, -0.2) or y0 < p.y:
                return vote
        if p.kind == 4:
            return vote
        options = []

        def compare(k, kind):
            if kind == "dash" and (not s["dashReady"] or air or a.stride.heading != k):
                return
            if kind == "jump" and (
                s["rays"][4] < 3.65
                or (not air and s["motionClip"] and s["motionClip"] not in ("AttackA", "AttackB"))
            ):
                return
            height = 0
            vy = math.sqrt(200.0) if kind == "jump" else s["vy"]
            high = s["rays"][4] - s["bodyHeight"] * 0.5
            extent = s["rays"][side(k)] - 0.33 if k else 99
            xs = [0]
            ys = [0]
            for frame in range(1, 39):
                if kind == "jump" or air:
                    vy -= 2 / 3
                    height += vy / 60
                    if height > high - 0.12:
                        return
                if kind == "dash":
                    dist = ADVANCE[frame]
                else:
                    dist = min(frame, 14) / 12
                if kind in ("move", "jump") and k:
                    dist = min(max(0, (p.edge(k) - x0) * k - 0.27), dist)
                x = k * min(max(0, extent), dist)
                if frame % 5 == 0 and not p.inside(x0 + x, -0.19) and kind != "base":
                    return
                xs.append(x)
                ys.append(height)
            if kind != "base" and (
                g.price(x0 + xs[-1], p.y, t) > 1.55 or not p.inside(x0 + xs[-1], -0.19)
            ):
                return
            risk, eta, clear = score(balls, xs, ys, kind, 13 if kind == "dash" else 0, self.last, t)
            options.append((risk, eta, clear, k, kind))

        compare(1 if code == 2 else -1 if code == 1 else 0, "base")
        if not options or options[0][1] > 15:
            return vote
        if not air:
            for k in (1, -1):
                compare(k, "move")
                compare(k, "dash")
        for k in (0, -1, 1):
            compare(k, "jump")
        if len(options) <= 1:
            return vote

        def rank(opt):
            risk, eta, gap, k, tag = opt
            pref = 0.062 if tag == "dash" else 0.035 if tag == "jump" else 0.0
            return risk + pref - 0.055 * min(1.4, gap) - 0.015 * min(18, eta)

        best = min(options[1:], key=rank)
        advantage = options[0][0] - best[0]
        # A lateral step can buy enough time to launch instead of jumping
        # through the near side of a descending projectile immediately.
        if best[1] - options[0][1] >= 10 and best[4] == "move" and advantage > 0:
            pass
        elif advantage < (0.53 if best[0] > 0.5 else 0.31):
            return vote
        if best[3] and best[4] in ("move", "jump") and not p.inside(x0 + 0.34 * best[3], -0.15):
            return vote
        if best[4] == "move" and s["motionClip"]:
            return vote
        if best[4] == "jump":
            self.active = p
        self.ordered = t
        d["lingering"] = dict(
            shots=[v[0] for v in balls],
            before=round(options[0][0], 2),
            after=round(best[0], 2),
            time=options[0][1],
            choice=best[4],
        )
        return (
            dict(jump=3, dash=6, move=0)[best[4]] + axis(best[3]),
            "volume_" + best[4],
            options[0][1],
            True,
        )
