"""Short-term hazard tracking. Unknown sightings stay unknown; missing
frames never turn a predicted hazard into free terrain."""

import math
from terrain import sign, axis, side, entities
from ripples import Ripples
from moving_field import project as mobile_projection
from danger_floor import decode, FloorWatch


def project(raw):
    marks = []
    for b in raw.get("visibleMechanisms") or ():
        spec, phase = mobile_projection(b) or decode(b)
        kind = b["label"].split("/")[0].lower()
        if spec == "points" and "trap" not in kind:
            continue
        if spec == "trap" and (b["label"].endswith("/Archer_Trap") or "_Trap_Sign_" in b["label"]):
            spec = "snare"
        if spec not in (
            "points",
            "emitter",
            "cloud",
            "beam",
            "transport",
            "spring",
            "snare",
            "tile",
            "ambiguous",
            "energy",
            "column",
        ):
            continue
        if spec == "cloud" and (kind.startswith("graphic") or kind == "display"):
            continue
        if min(b["right"] - b["left"], b["top"] - b["bottom"]) <= 0:
            continue
        marks.append(
            dict(
                role=spec,
                phase=phase,
                **{k: b[k] for k in ("id", "left", "right", "top", "bottom")},
            )
        )
    return dict(
        available=not raw.get("mechanismReadFailed", False) and raw.get("mechanismSeen", 0) > 0,
        marks=marks,
    )


class LocalField:
    def __init__(self, animated=False, sustained=False):
        self.floor = FloorWatch(sustained) if animated else None
        self.known = {}
        self.front = Ripples()
        self.last = None
        self.seen = set()
        self.arm = -99
        self.memory = {}
        self.periods = {}
        self.warning = None
        self.last_jump = -99
        self.prev = {}
        self.proven = {}
        self.misses = 0

    def observe(self, s, t, ev):
        self.front.observe(s, t)
        if self.floor:
            self.floor.observe(s, t, ev)
        scan = s.get("scene_surfaces") or {}
        if scan.get("available"):
            self.last = t
            for q in scan["marks"]:
                self.known[q["id"]] = (t, q)
        for hit in ev["ledger"]["contacts"]:
            if hit["damage"] or hit["absorbed"] or hit["evaded"]:
                self.memory[hit["uid"]] = t
                if not hit["shot"] and not hit["move"] and hit["channel"] == "Ranged":
                    self.proven[hit["uid"]] = (t, hit["event_x"], hit["event_y"])
        for q in entities(s):
            if q["width"] > 0 or q["height"] > 0 or q["kind"] != "Unspecified":
                continue
            age = q["age"]
            if age is None:
                continue
            old = self.prev.get(q["uid"])
            if old and old[0] == q["clip"] and age > old[1] and t - old[2] == 1:
                rate = 1 / (age - old[1])
                if 4 <= rate <= 500:
                    self.periods[(q["uid"], q["clip"])] = rate
            self.prev[q["uid"]] = (q["clip"], age, t)

    def choose(self, s, t, d, a, vote):
        if (
            d["task"] not in ("fight", "explore", "exit", "reward", "gear")
            or s["blocked"]
            or vote[0] == 98
        ):
            return vote
        if self.floor:
            safe = self.floor.choose(s, t, d, a, vote)
            if safe:
                return safe
        code, why, eta, impact = vote
        x, y = s["footX"], s["footY"]
        candid = []
        for uid, (at, z) in self.known.items():
            if t - at > 56:
                continue
            kind = z["role"]
            tx = 0.5 * (z["left"] + z["right"])
            ty = 0.5 * (z["bottom"] + z["top"])
            if kind == "points":
                if z["left"] - 1.2 < x < z["right"] + 1.2 and 0.75 < ty - y < 3.1 and y < ty:
                    candid.append(("spikes", uid, 0, tx - x, ty - y))
            if kind == "cloud" and any(
                abs(px - tx) < 1.18 and abs(py - ty) < 1.2 for mark, px, py, up in a.spring.anchors
            ):
                # Same public sprite as the observed launcher during recovery.
                # Suppressing an unproven particle hazard must not suppress
                # any actual overlapping projectile or impact.
                if not any(
                    abs(mx - tx) + abs(my - ty) < 0.4 for last, mx, my in self.proven.values()
                ):
                    continue
            if kind == "cloud" and t - at <= 7 and abs(x - tx) < 2.8 and abs(y - ty) < 2.1:
                candid.append(("vapor", uid, 2, tx - x, ty - y))
        for p in s["orbs"]:
            name = p["name"].split("(")[0]
            if name not in (
                "FlameFlowerProjectile",
                "ArcherStatueProjectile",
                "LionStatueProjectile",
            ):
                continue
            dx = p["x"] - x
            dy = p["y"] - y - 0.45
            if abs(dx) > 8 or abs(dy) > 8:
                continue
            for f in range(1, 16):
                fx = dx + p["vx"] * f - s["vx"] / 60 * min(7, f)
                fy = (
                    dy
                    + p["vy"] * f
                    - (0 if s["grounded"] else (s["vy"] * f - (f + 1) * f / 3) / 60)
                )
                if abs(fx) < 0.97 and abs(fy) < 1.07:
                    candid.append(("emission", p["id"], f, dx, dy))
                    break
        for q in entities(s):
            if q["uid"] not in a.wave.devices or abs(q["dx"]) > 4.1:
                continue
            if q["clip"] == "Attack_Ready" and q["age"] is not None:
                lead = max(0, round((1 - q["age"]) * self.periods.get((q["uid"], q["clip"]), 48)))
                if lead < 21:
                    candid.append(("stationary", q["uid"], lead, q["dx"], q["dy"]))
            elif q["clip"] == "Attack" and (q["age"] or 0) < 0.18:
                candid.append(("stationary", q["uid"], 0, q["dx"], q["dy"]))
        if not any(v[0] == "spikes" for v in candid):
            ripple = self.front.cross(s, t, d, a, vote)
            if ripple:
                return ripple
        if not candid:
            return vote
        kind, uid, wait, dx, dy = min(candid, key=lambda q: q[2])
        d["field"] = dict(
            classification=kind,
            uid=uid,
            eta=wait,
            seen=self.last,
            dx=round(dx, 3),
            dy=round(dy, 3),
            prior=code,
        )
        if impact and 6 <= code <= 8 or s["motionClip"] == "Skill":
            return vote
        if t < self.arm and s["motionClip"] == "Dash" and a.stride.protected:
            return 0, "keep_device_dash", wait, True
        if kind == "spikes":
            if 3 <= code <= 5 and not s["grounded"] and s["vy"] > -4.6 and dy < 2.6:
                return code % 3, "avoid_low_spikes", wait, False
            return vote
        if s["motionClip"] == "Dash":
            return vote
        k = a.stride.heading or s["facing"]
        run = min(2.69, s["rays"][side(k)] - 0.32)
        floor = any(
            m.kind in (1, 2) and m.inside(x + k * run, -0.28) and -0.23 < y - m.y <= 2.9
            for m in a.g.nodes
        )
        hazard = a.g.price(x + k * run, y, t) > 3.8
        if wait <= 6 and run > 0.75 and floor and not hazard and s["dashReady"]:
            self.arm = t + 13
            return 6 + axis(k), "avoid_" + kind, wait, True
        if (
            kind == "stationary"
            and wait < 16
            and s["grounded"]
            and t - self.last_jump >= 28
            and s["rays"][4] > 3.44
        ):
            self.last_jump = t
            return 3 + axis(-dx), "rise_above_device", wait, True
        if (
            kind == "vapor"
            and s["grounded"]
            and s["rays"][side(-sign(dx))] > 1.25
            and abs(dx) < 1.6
        ):
            return axis(-dx), "avoid_cloud", wait, True
        if wait < 15 and 12 <= code <= 14:
            return code % 3, "save_device_dash", wait, False
        return vote
