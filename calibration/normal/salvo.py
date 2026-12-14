"""Space reservation for a visible, delayed volley and ground snares.
Act only on current telegraphs, projected motion and past sightings.
"""

from terrain import axis, entities, side, sign


def exit_direction(s, center):
    x = s["footX"]

    def score(k):
        distance = (x - center) * k
        room = s["rays"][side(k)] + distance
        # We have to clear the full zone first. Only then prefer short travel.
        return (room >= 6.05, min(8, room) + 0.45 * distance, k == s["facing"])

    return max((-1, 1), key=score)


class Volley:
    def __init__(self):
        self.wind = None
        self.arc = None
        self.floor = {}
        self.vault = None
        self.last_jump = -90
        self.cover_until = -1
        self.last_fire = -55
        self.consumed = set()
        self.head_ready = False

    def observe(self, s, t):
        self.head_ready = bool(s.get("skill1Ready") and not s.get("hasLooseHead"))
        scan = s.get("scene_surfaces") or {}
        if scan.get("available"):
            for q in scan["marks"]:
                if q["role"] == "snare":
                    x = (q["left"] + q["right"]) * 0.5
                    y = (q["top"] + q["bottom"]) * 0.5
                    self.floor[q["id"]] = (t, x, y)
        self.floor = {uid: v for uid, v in self.floor.items() if t - v[0] <= 9}
        units = entities(s)
        for u in units:
            if u["clip"] != "AttacKB_Loop" or (u["age"] or 0) < 0.70:
                continue
            self.wind = dict(uid=u["uid"], stamp=t, phase=u["age"], x=u["x"])
        rain = [
            v
            for v in s["orbs"]
            if v["src"] != s["playerId"] and v["name"].startswith("Hunter_ArrowRain")
        ]
        wind = self.wind
        if wind and t - wind["stamp"] > 20:
            self.wind = None
        if wind and not self.arc:
            q = next((u for u in units if u["uid"] == wind["uid"]), None)
            if q and q["clip"] == "AttackB_Attack" and wind["phase"] > 0.90:
                # Aiming follows the player through the windup. Running early
                # draws arrows to the wall. Leave as the attack animation starts.
                self.start(s, t, q["uid"], s["footX"])
                self.wind = None
        if rain:
            xs = [u["x"] for u in rain]
            if not self.arc:
                self.start(s, t, rain[0]["src"], (min(xs) + max(xs)) * 0.5)
            a = self.arc
            a["seen"] = t
            for p in rain:
                if p["id"] not in self.consumed:
                    self.consumed.add(p["id"])
                    a["lo"] = min(a["lo"], p["x"])
                    a["hi"] = max(a["hi"], p["x"])
                    a["n"] += 1
        elif self.arc:
            a = self.arc
            if (a["n"] and t - a["seen"] > 6) or (not a["n"] and t - a["start"] > 82):
                self.arc = None

    def start(self, s, t, uid, center):
        self.arc = dict(
            uid=uid,
            center=center,
            side=exit_direction(s, center),
            start=t,
            lo=center,
            hi=center,
            seen=t,
            n=0,
            turned=False,
        )
        self.consumed.clear()

    def evade(self, s, t, d, alerts):
        if not self.arc:
            if self.wind and self.wind["phase"] > 0.91 and t - self.wind["stamp"] <= 4:
                if any(0 <= e <= 7 for e, _, _ in alerts):
                    return
                d["aim_hold"] = dict(self.wind)
                return 0, "reserve_volley", 0, False
            return
        a = self.arc
        x = s["footX"]
        k = a["side"]
        far = (
            max(a["hi"] if k == 1 else -a["lo"], k * a["center"] + (4.62 if a["n"] < 12 else 3.50))
            + 1.42
        )
        gap = far - k * x
        room = s["rays"][side(k)]
        if room < 0.56 and gap > 0.20:
            if not a["turned"] and s["rays"][side(-k)] > 8 and t - a["start"] <= 20:
                a["side"] = -k
                a["turned"] = True
                return self.evade(s, t, d, alerts)
            # At the limit of travel, use individual contact predictions.
            return
        d["volley"] = dict(a, remaining=round(gap, 2))
        immediate = any(0 <= e <= 5 and j not in ("rain", "delayed_shot") for e, j, _ in alerts)
        if immediate:
            return
        if s["motionClip"] == "Dash":
            return 0, "maintain_volley_dash", 0, True
        if gap > 0:
            if s["dashReady"] and room > 2.75 and gap >= 1.95 and s["facing"] == k:
                return 6 + axis(k), "volley_dash", 0, True
            return axis(k), "volley_exit", 0, True
        if (
            gap < -0.90
            and self.head_ready
            and t - self.last_fire > 54
            and s["facing"] == -k
            and not s["motionClip"]
        ):
            self.last_fire = t
            return 12 + axis(-k), "throw_beyond_volley", 0, False
        return 0, "volley_stand_clear", 0, True

    def snares(self, s, t, d, vote):
        # Motion into the snare matters. Tracking projectiles alone misses
        # the brief ground contact that prevents subsequent evasion.
        code, _why, _eta, impact = vote
        if t < self.cover_until and s["motionClip"] == "Dash":
            return 0, "cover_snare", 0, True
        if self.vault:
            hop, start_x, k = self.vault
            if t - hop > 50 or (s["grounded"] and t - hop > 6) or (s["footX"] - start_x) * k > 1.24:
                self.vault = None
            elif not s["grounded"] and not (impact and 6 <= code <= 8):
                if s["vy"] < 0 and s["airJumpCount"] == 0 and s["rays"][4] > 3.5 and t - hop >= 12:
                    return 3 + axis(k), "extend_snare", 0, True
                return axis(k), "clear_snare", 0, True
        if not self.floor or s["motionClip"] in ("Dash", "Skill") or (impact and 6 <= code <= 8):
            return vote
        x, y = s["footX"], s["footY"]
        k = (-1 if code % 3 == 1 else 1 if code % 3 == 2 else 0) if code < 18 else 0
        if not k and abs(s["vx"]) > 0.85:
            k = sign(s["vx"])
        targets = []
        for uid, (at, tx, ty) in self.floor.items():
            dx = tx - x
            dy = y - ty
            if not -0.35 <= dy <= 2.4:
                continue
            if dy > 0.63 and s["vy"] > -3:
                continue
            if (k * dx > 0.10 and abs(dx) < 2.12) or abs(dx) < 0.91:
                targets.append((abs(dx), uid, dx, dy, tx, t - at))
        if not targets:
            return vote
        mag, uid, dx, dy, tx, stale = min(targets)
        d["snare"] = dict(uid=uid, dx=round(dx, 3), dy=round(dy, 3), since=stale, old=code)
        k = k or (sign(dx) if mag > 1 else -sign(dx))
        if s["rays"][side(k)] < 1.0:
            k = -k
        if s["grounded"] and s["rays"][4] > 2.9 and t - self.last_jump >= 14:
            self.vault = (t, tx, k)
            self.last_jump = t
            return 3 + axis(k), "vault_snare", 0, True
        if s["dashReady"] and s["rays"][side(k)] > 2 and (dy < 1 or s["vy"] < -6):
            self.cover_until = t + 15
            return 6 + axis(k), "through_snare", 0, True
        if mag > 0.84 and s["grounded"]:
            return 0, "brake_snare", 0, False
        return axis(k), "step_snare", 0, True
