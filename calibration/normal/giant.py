"""Use the observed hurtbox, not the boss root (which is stationary).
Only positions already sampled in the live scene may enter this history."""

from basech import *
from terrain import sign, axis, side
from journey import cmd
from pilot54 import pulse
from collections import deque


def geometry(s, k):
    hull = s["enemyBoxes"][4 * k : 4 * k + 4]
    l, b, r, h = hull
    foe = entities(s)[k]
    x = (l + r) * 0.5
    # The collider and player foot may use a different pivot than the actor.
    floor = s["footY"] + s["bodyHeight"] * 0.5 - s["rays"][12] + 0.03
    if s["grounded"]:
        floor = s["footY"]
    return dict(
        id=foe["uid"],
        type=foe["kind"],
        x=x,
        dx=x - s["footX"],
        offset=x - foe["x"],
        left=l,
        right=r,
        bottom=b,
        top=h,
        h=h - b,
        w=r - l,
        ground=floor,
        gap=b - floor,
        hp=foe["hp"],
        full=foe["maxhp"],
        immune=foe["immune"],
        pose=foe["clip"],
        progress=foe["age"],
    )


class MotionHazard:
    def __init__(self):
        self.history = deque(maxlen=42)
        self.last = None
        self.alert = []
        self.last_dodge = -999
        self.cooldown = {}
        self.pos = None

    def update(self, s, t):
        offers = [(i, v) for i, v in enumerate(entities(s)) if v["maxhp"] >= 1]
        if not offers:
            return None
        key, actor = max(offers, key=lambda z: (z[1]["maxhp"], z[1]["hp"]))
        p = geometry(s, key)
        if self.last is not None and t == self.last:
            return self.pos
        if self.history and (p["id"] != self.history[-1]["id"] or t - self.last > 12):
            self.history.clear()
        p["t"] = t
        self.history.append(p)
        self.pos = p
        self.last = t
        return p

    def risk(self, s, t):
        p = self.update(s, t)
        out = []
        self.alert = out
        if not p:
            return out
        if len(self.history) > 1:
            q = self.history[-2]
            dt = max(1, p["t"] - q["t"])
            vx = (p["x"] - q["x"]) / dt
            vy = (p["bottom"] - q["bottom"]) / dt
            width = (p["w"] - q["w"]) / dt
            rel = p["offset"]
            # Fast downward displacement near the normal vertical axis.
            peak = max(v["bottom"] for v in list(self.history)[-7:])
            if (
                abs(rel) < 0.80
                and peak - p["bottom"] > 0.75
                and vy < -0.045
                and p["gap"] < 1.93
                and p["w"] < 4.08
            ):
                out.append(("down", 6, round(vy, 4)))
            if abs(rel) > 1.0 and rel * vx < 0 and abs(vx) > 0.045 and p["w"] > 3.74:
                # The advancing sweep is differentiated from the earlier away motion.
                if abs(rel) <= 3.25 and (p["w"] > 3.82 or width > 0.013):
                    out.append(("sweep", 7, round(vx, 4)))
        for u, shot, delta in pulse(s, s.get("vx", 0)):
            if 0 < delta < 14:
                out.append(("orb", int(delta), 0.0))
        return out

    def evade(self, s, t, direction):
        readings = self.risk(s, t)
        if t - self.last_dodge < 13:
            return 0, "protect"
        urgent = [p for p in readings if p[1] <= 10 and self.cooldown.get(p[0], -1) <= t]
        if not urgent:
            return None
        cause, delay, speed = min(urgent, key=lambda a: a[1])
        if cause == "sweep":
            direction = 1 if speed < 0 else -1
        if s["rays"][side(direction)] < 2:
            direction = -direction
        if s["dashReady"] and s["motionClip"] != "Dash":
            self.cooldown[cause] = t + (29 if cause != "orb" else 8)
            self.last_dodge = t
            return (8 if direction > 0 else 7), "evade_" + cause
        if s["grounded"] and s["motionClip"] != "Dash" and cause != "orb":
            self.cooldown[cause] = t + 14
            return 3, "lift_" + cause
        return None

    def passive(self, s, t, kind):
        p = self.update(s, t)
        if not p:
            return None
        d = sign(p["dx"])
        if kind == "observe":
            return cmd(t, "observe", 0, "passive", slot=p["id"], hull=p)
        move = 0
        why = "hold_region"
        if abs(p["dx"]) < 4.2:
            move = 1 if p["dx"] > 0 else 2
            why = "make_space"
        if kind == "dodge":
            option = self.evade(s, t, d)
            if option:
                move, why = option
        return cmd(t, "observe", move, why, slot=p["id"], hull=p, warning=self.alert)


class Striker(MotionHazard):
    """Closed loop air attacks against a moving large box. No absolute world coordinates."""

    def __init__(self, types):
        super().__init__()
        self.types = set(types)
        self.last_throw = -120
        self.last_jump = -90
        self.last_attack = -90
        self.seen = set()
        self.touchdown = None
        self.enemy_health = None

    def risk(self, s, t):
        alerts = [q for q in super().risk(s, t) if q[0] != "sweep"]
        p = self.pos
        if not p:
            return alerts
        if len(self.history) >= 2:
            q = self.history[-2]
            turn = (p["x"] - q["x"]) / max(1, p["t"] - q["t"])
            origin = p["x"] - p["offset"]
            shift = s["footX"] - origin
            extent = abs(p["offset"])
            # Swing passes a different player x at a different age. Detect the
            # leading edge, never the slow return to neutral.
            if (
                p["offset"] * turn < 0
                and abs(turn) > 0.057
                and p["bottom"] > p["ground"] + 1.06
                and p["w"] > 3.76
            ):
                distance = (p["offset"] - 0.33 * shift) * (-sign(turn))
                trigger = 1.64 if turn < 0 else 2.25
                if -0.2 < distance < trigger:
                    alerts.append(("sweep", 6, round(turn, 4)))
        # Several live homing projectiles have a zero size in the standard
        # sensor. Use paired relative velocity and an uncertainty envelope.
        hazard = []
        for q in s["orbs"]:
            if q["src"] != p["id"]:
                continue
            dx = q["x"] - s["footX"]
            dy = q["y"] - s["footY"] - s["bodyHeight"] * 0.5
            if abs(dx) > 6.5 or abs(dy) > 5:
                continue
            for lead in range(1, 11):
                hx = dx + lead * (q["vx"] - s["vx"] / 60)
                hy = dy + lead * q["vy"]
                if not s["grounded"]:
                    hy -= lead * s["vy"] / 60.0 - lead * (lead + 1) / 180.0
                if abs(hx) < 1.26 and abs(hy) < 1.20 and dx * q["vx"] + dy * q["vy"] < 0.08:
                    hazard.append(("orb", lead, 0.0))
                    break
        if hazard:
            alerts.append(min(hazard, key=lambda x: x[1]))
        self.alert = alerts
        return alerts

    def plan(self, s, t, owner):
        roster = entities(s)
        relevant = [v for v in roster if v["kind"] in self.types]
        if not relevant or len(s.get("enemyBoxes") or ()) < 4 * len(roster):
            return None
        p = self.update(s, t)
        if not p:
            return None
        x = s["footX"]
        y = s["footY"]
        root = p["x"] - p["offset"]

        def decide(key, caption):
            return cmd(
                t, "boss", key, caption, slot=p["id"], hull=p, warning=self.alert, stage="boss"
            )

        if s["grounded"]:
            self.touchdown = t
        # The static root alone can be several units away from the observed target.
        focus = p["x"] if abs(p["offset"]) < 1.48 else root
        if p["type"] != "Yggdrasil":
            # The root can sit beyond the traversable floor. Aim at the
            # closest exposed edge. Defer to crowd control if it disappears.
            if (
                p["type"] not in self.types
                or p["w"] <= 0.02
                or p["h"] <= 0.02
                or p["immune"]
                and any(
                    q["kind"] not in self.types
                    and q["hp"] >= 1
                    and not q["immune"]
                    and abs(q["dx"]) < 6
                    for q in roster
                )
            ):
                return None
            focus = (
                max(p["left"] + 0.32, min(p["right"] - 0.32, p["x"]))
                if p["w"] < 2.0
                else (p["left"] + 0.35 if x < p["x"] else p["right"] - 0.35)
            )
        dx = focus - x
        face = s["facing"]
        danger = self.evade(s, t, sign(root - x))
        if danger:
            return decide(*danger)
        clip = s["motionClip"]
        if clip == "Dash" and t - self.last_dodge < 14:
            return decide(0, "shield")
        d = axis(dx, 0.24)
        target_side = sign(p["dx"])
        free = not clip
        gap = p["bottom"] - y
        rising = s["vy"] > 0
        air = not s["grounded"]
        reach_x = p["left"] - 1.06 < x < p["right"] + 1.06
        reach_y = gap < 1.24 and y < p["top"] - 0.06
        ahead = abs(p["dx"]) < p["w"] * 0.35 or p["dx"] * face > 0
        # A throw is a commitment. Suppress it during visible anticipation,
        # including the start of lateral motion, before the dash reaction.
        outgoing = any(
            o["src"] == p["id"] and abs(o["x"] - x) < 5.3 and abs(o["y"] - y) < 6.0
            for o in s["orbs"]
        )
        falling = len(self.history) > 1 and self.history[-2]["bottom"] - p["bottom"] > 0.17
        caution = outgoing or falling or p["gap"] > 3.18 or abs(p["offset"]) > 1.25 or p["w"] > 3.96
        can_fire = (
            s.get("skill1Ready")
            and not s.get("hasLooseHead")
            and t - self.last_throw > 26
            and not caution
        )
        # Only use an already visible rectangle and current action state.
        if (
            can_fire
            and -0.7 < gap < 0.91
            and abs(p["dx"]) <= 4.8
            and not p["immune"]
            and (free or clip in ("AttackA", "AttackB", "JumpAttack"))
        ):
            self.last_throw = t
            return decide(12 + axis(p["dx"], 0.12), "targeted_throw")
        if p["immune"]:
            return decide(d, "wait_for_target")
        if (
            reach_x
            and reach_y
            and ahead
            and (not air or s["vy"] > -8)
            and t - self.last_attack >= 8
        ):
            self.last_attack = t
            return decide(9 + axis(p["dx"], 0.76), "air_strike" if air else "strike")
        if (
            s["grounded"]
            and abs(dx) < 4.8
            and gap > 1.02
            and t - self.last_jump >= 11
            and clip not in ("Skill",)
        ):
            self.last_jump = t
            return decide(3 + d, "takeoff")
        if (
            air
            and s["airJumpCount"] == 0
            and -11 < s["vy"] < 2.8
            and t - self.last_jump >= 12
            and gap > 0.7
            and free
            and abs(dx) < 5.0
        ):
            self.last_jump = t
            return decide(3 + d, "vertical_correction")
        if not ahead and abs(p["dx"]) < 3.0 and reach_y:
            return decide(1 if target_side < 0 else 2, "face")
        return decide(d, "align")
