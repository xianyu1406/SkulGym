"""Threat memory for groups of projectiles. Decisions use current projectile
positions, measured velocity changes, and a finite history of observed releases.
"""

import math
from terrain import entities, axis, side, sign


class Hazards:
    def __init__(self):
        self.tracks = {}
        self.samples = {}
        self.shelter = None
        self.umbrella = -99
        self.last_vault = -99
        self.returning = None
        self.last_cast = -99
        self.gaps = {}

    def tick(self, s, t, ledger):
        for h in ledger["contacts"]:
            if h["shot"] and (h["evaded"] or h["damage"] or h["absorbed"]):
                self.gaps[h["shot"]] = t
        fresh = {}
        for p in s["orbs"]:
            if p["src"] == s["playerId"] or "BigShuriken" not in p["name"]:
                continue
            uid = p["id"]
            vx = p["vx"]
            old = self.tracks.get(uid)
            turning = bool(old and (old["inbound"] or (abs(vx) > 0.008 and vx * old["vx0"] < 0)))
            fresh[uid] = dict(
                vx0=old["vx0"] if old else vx,
                vy0=old["vy0"] if old else p["vy"],
                inbound=turning,
                dx=p["x"] - s["footX"],
                dy=p["y"] - s["footY"] - 0.48,
                vx=vx,
                vy=p["vy"],
                age=1 + old["age"] if old else 1,
                source=p["src"],
                name=p["name"].split("(")[0],
                id=uid,
            )
        self.tracks = fresh

    def area(self, s, t, d):
        clouds = [
            p
            for p in s["orbs"]
            if p["name"].startswith("Hunter_ArrowRain") and p["src"] != s["playerId"]
        ]
        hunters = [v for v in entities(s) if v["clip"] == "AttacKB_Loop" and (v["age"] or 0) > 0.79]
        if hunters and not self.shelter:
            self.shelter = dict(center=hunters[0]["x"], lo=0.0, hi=0.0, t=t, stamp=t, n=0, side=0)
        if clouds:
            xx = [q["x"] for q in clouds]
            if not self.shelter:
                self.shelter = dict(
                    center=(min(xx) + max(xx)) * 0.5, lo=0.0, hi=0.0, t=t, stamp=t, n=0, side=0
                )
            a = self.shelter
            a["n"] += 1
            a["stamp"] = t
            a["lo"] = max(-6.0, min(a["lo"], min(xx) - a["center"]))
            a["hi"] = min(6.0, max(a["hi"], max(xx) - a["center"]))
        a = self.shelter
        if not a:
            return
        if t - a["stamp"] > (23 if a["n"] else 145):
            self.shelter = None
            return
        x = s["footX"]
        u = x - a["center"]
        if a["side"] == 0:
            a["side"] = max(
                (-1, 1),
                key=lambda k: (
                    min(7.0, s["rays"][side(k)]) + k * u * 1.65 + 0.3 * (k == s["facing"])
                ),
            )
        k = a["side"]
        edge = max(4.27, 1.1 + (a["hi"] if k > 0 else -a["lo"]))
        if u * k < edge and s["rays"][side(k)] < 0.55:
            if u * k < 2.5 and s["rays"][side(-k)] > 4.8:
                k = -k
                a["side"] = k
            else:
                return
        d["rain_zone"] = dict(a)
        if u * k < edge:
            if s["motionClip"] == "Dash":
                return 0, "cross_rain", 0, True
            if (
                s["dashReady"]
                and s["grounded"]
                and s["facing"] == k
                and u * k < edge - 1.73
                and s["rays"][side(k)] > 2.6
            ):
                return 6 + axis(k), "evacuate_rain", 1, True
            return axis(k), "leave_rain", 0, True
        if s["motionClip"] == "Dash":
            return 0, "complete_exit", 0, True
        if t - self.last_cast > 50 and u * k < 6.0 and not s["motionClip"] and s["grounded"]:
            if s["facing"] == k:
                return axis(-k), "face_outside", 0, False
            self.last_cast = t
            return 12 + axis(-k), "ranged_counter", 0, False
        return 0, "outside_rain", 0, True

    def cover(self, s, t, d, a, alerts, monitor_rain=True):
        lane = self.area(s, t, d) if monitor_rain else None
        if lane:
            return lane
        if not self.tracks:
            return
        if any(
            q[0] <= 7 and q[1] in ("flash", "expansion", "swing", "ranged_swing") for q in alerts
        ):
            return
        near = []
        for key, q in self.tracks.items():
            x, y = q["dx"], q["dy"]
            vx, vy = q["vx"], q["vy"]
            if abs(x) > 7.5 or abs(y) > 4.5:
                continue
            if abs(y) < 1.55 and abs(x) < 4 and (0.017 < abs(vx) < 0.105 or x * vx < 0):
                # Near the return point even the sign of velocity can
                # change. Include a possible reversal, not just a straight ray.
                if x * vx > 0 and abs(x) > 2.0 and q["inbound"]:
                    continue
                eta = max(0, (abs(x) - 1.28) / max(abs(vx), 0.085))
                if eta < 26:
                    near.append((eta, key, q))
        if not near:
            return
        eta, key, q = min(near)
        d["disc"] = q | dict(eta=round(eta, 2))
        if s["motionClip"] == "Dash":
            if a.stride.protected and t - a.stride.used < 12:
                return 0, "keep_disc_cover", int(eta), True
            return
        if not s["grounded"] or s["motionClip"] == "Skill":
            return
        toward = sign(q["dx"])
        if (
            7 <= eta <= 20
            and s["rays"][4] > 4.7
            and t - self.last_vault > 42
            and (not s["dashReady"] or abs(q["vx"]) < 0.121 or q["inbound"])
        ):
            self.last_vault = t
            return 3, "vault_disc", int(eta), True
        if 0 <= eta <= 6 and s["dashReady"] and t - self.gaps.get(key, -100) > 5:
            if s["rays"][side(toward)] > 1.33:
                return 6 + axis(toward), "sweep_disc", int(eta), True
        if eta < 17 and not s["motionClip"] and s["rays"][side(-toward)] > 2.0:
            return axis(-toward), "make_space_disc", int(eta), True
