"""Causal floor exposure, independent of stage labels and world coordinates.
Each camera sample may contain a tile's public animation frame. Treat static
spines and one-shot tile attacks separately. Never read a hidden damage timer.
"""

from terrain import axis, side, sign


def decode(mark):
    role = mark["role"]
    owner, _, sprite = mark["label"].partition("/")
    if role == "points" and owner.lower().startswith("carpetspiketrap"):
        return "ambiguous", None
    if role == "points" and owner.lower() == "body" and sprite.startswith(("Attack_", "Idle_")):
        tick = sprite.split("_")[-1]
        if tick.isdecimal() and 0.44 < mark["right"] - mark["left"] < 3.5:
            return "tile", (int(tick) if sprite.startswith("Attack_") else -1)
    if role == "cloud" and (
        owner.lower().startswith("effectpoolinstance") or sprite.startswith("StatusEffect_")
    ):
        # Particle effects can come from the player's current food or from
        # a status on a monster. Without ownership, a visual effect alone
        # is insufficient to brake a dash. Projectile checks remain active.
        return "ambiguous", None
    if role == "cloud" and owner.lower() == "body" and sprite.startswith("Idle_"):
        # Several launcher sprites had a cloud-like parent. They produced
        # strong vertical impulses, no damage receipt. Do not call these safe.
        return "ambiguous", None
    return role, None


def remaining_y(s, h):
    if s["grounded"] or s["motionClip"] == "Dash":
        return s["footY"]
    return s["footY"] + max(-21 * h / 60, (s["vy"] * h - h * (h + 1) / 3) / 60)


class FloorWatch:
    def __init__(self, sustained=False):
        self.sustained = sustained
        self.since = {}
        self.spent = {}
        self.last = -50
        self.until = -1
        self.thorns = {}
        self.tiles = {}
        self.last_scan = None
        self.drift = None
        self.latest = {}

    def observe(self, s, t, ev):
        scan = s.get("scene_surfaces") or {}
        if scan.get("available"):
            self.last_scan = t
            for m in scan["marks"]:
                uid = m["id"]
                cy = (m["bottom"] + m["top"]) * 0.5
                cx = (m["left"] + m["right"]) * 0.5
                spec = m["role"]
                if spec == "points":
                    self.thorns[uid] = (t, m["left"], m["right"], cy)
                if spec != "tile":
                    continue
                phase = m.get("phase")
                if phase is None or phase < 0 or phase >= (10 if self.sustained else 4):
                    self.since.pop(uid, None)
                    self.tiles.pop(uid, None)
                    continue
                # In the recorded floor attacks body graphic index 2 is
                # present just before impact. Only advance time if continuity
                # is established. Re-used instance IDs require a new origin.
                old = self.since.get(uid)
                if (
                    old
                    and t - old[1] <= 8
                    and old[2] <= phase
                    and abs(cx - old[3]) + abs(cy - old[4]) < 0.15
                ):
                    start = old[0]
                else:
                    start = t - round(phase * 7.2)
                self.since[uid] = (start, t, phase, cx, cy)
                self.tiles[uid] = (t, cx, cy, start + 18, phase)
        for r in ev["ledger"]["contacts"]:
            if not (r["damage"] or r["absorbed"] or r["evaded"]):
                continue
            if r["shot"] or r["channel"] != "Ranged":
                continue
            for uid, (_at, left, right, cy) in self.thorns.items():
                if abs(r["event_x"] - (left + right) / 2) + abs(r["event_y"] - cy) < 0.25:
                    self.latest[uid] = t
        self.tiles = {
            k: m
            for k, m in self.tiles.items()
            if t - m[0] <= 9 and m[3] >= t - (55 if self.sustained else 7)
        }
        if t % 50 == 0:
            self.thorns = {k: m for k, m in self.thorns.items() if t - m[0] < 66}

    def warnings(self, s, t, code):
        x, y = s["footX"], s["footY"]
        motion = 0.0 if code == 96 else s["vx"] / 60
        if not (s["motionClip"] or code >= 9) and code % 3:
            motion = (1 if code % 3 == 2 else -1) * max(0.081, abs(motion))
        out = []
        for uid, (stamp, cx, cy, due, _phase) in self.tiles.items():
            if self.sustained and -54 <= due - t <= 19:
                # The spikes remain extended after onset. Use a swept foot
                # position, including the drop initiated on a thin floor.
                for h in range(max(0, due - t), min(20, due - t + 55)):
                    dy = (
                        (y - cy - 0.15 - 0.00556 * h * (h + 1))
                        if code == 96
                        else remaining_y(s, h) - cy
                    )
                    if dy > 0.79 and code != 96 and y - cy > 0.80:
                        continue
                    if not -0.42 <= dy <= 0.96:
                        continue
                    if abs(x + motion * min(10, h) - cx) < 0.91:
                        out.append((h, "tile", uid, cx - x, cy - y, stamp))
                        break
                continue
            if not -4 <= due - t <= 19:
                continue
            h = max(0, due - t)
            vertical = remaining_y(s, h) - cy
            if not -0.50 <= vertical <= 1.0:
                continue
            projected = x + motion * min(h, 9)
            if min(abs(projected - cx), abs(x - cx)) <= 0.95:
                out.append((h, "tile", uid, cx - x, cy - y, stamp))
        for uid, (stamp, left, right, cy) in self.thorns.items():
            if t - stamp > 46 or not (-0.18 <= y - cy <= 4.9) or s["vy"] > 2.1:
                continue
            for h in (0, 2, 4, 6, 8, 10, 12):
                if t + h - self.latest.get(uid, -100) < 58:
                    continue
                if remaining_y(s, h) - cy > 0.92:
                    continue
                forecast = x + motion * h
                if left + 0.2 < forecast < right - 0.2:
                    # A higher measured floor between player and sprite can
                    # support us. Avoid suppressing movement on that floor.
                    if s["rays"][12] - 0.46 < y - cy - 0.85 and s["rays"][12] < 7:
                        continue
                    out.append((h, "thorns", uid, (left + right) / 2 - x, cy - y, stamp))
                    break
        return sorted(out)

    def choose(self, s, t, d, agent, vote):
        code, _reason, _eta, urgent = vote
        if self.drift:
            when, k, p = self.drift
            if (
                (s["grounded"] and t > when + 5)
                or t - when > 36
                or s["vy"] > 16
                or s["enemyCount"]
                or not p.inside(s["footX"] + k * 0.55, -0.13)
            ):
                self.drift = None
            elif not s["grounded"] and not urgent and s["rays"][side(k)] > 1.0:
                return axis(k), "remain_on_heading", 0, True
        if t < self.until and s["motionClip"] == "Dash" and agent.stride.protected:
            return 0, "guard_floor", 0, True
        if (
            (code == 96 and not self.sustained)
            or code >= 98
            or s["blocked"]
            or s["motionClip"] == "Skill"
        ):
            return
        warnings = self.warnings(s, t, code)
        if not warnings:
            return
        gap, role, uid, dx, dy, stamp = warnings[0]
        d["floor_alert"] = dict(
            lead=gap, role=role, uid=uid, dx=round(dx, 2), dy=round(dy, 2), age=t - stamp, old=code
        )
        if code == 96:
            if role == "tile" and s["grounded"] and -0.35 > dy > -2.9 and gap <= 14:
                return 0, "defer_unsafe_drop", gap, True
            return
        if 3 <= code <= 8 and (urgent or 3 <= code <= 5):
            return
        if s["motionClip"] == "Dash":
            if agent.stride.protected:
                return 0, "guard_floor", gap, True
            return
        if gap > 13 or t - self.last < 10:
            return
        # Upward clearance must include any visible overhanging spines.
        x = s["footX"]
        blocked = any(
            left - 0.45 < x < right + 0.45 and 0.98 < cy - s["footY"] < 3.8
            for _, left, right, cy in self.thorns.values()
        )
        room = s["rays"][4]
        k = sign(code % 3 - 1.5) if code < 18 and code % 3 else 0
        if role == "thorns" and not k:
            k = -sign(dx)
        if k and s["rays"][side(k)] < 0.80:
            k = -k
        early = (
            gap >= 6
            or role == "thorns"
            or (self.sustained and role == "tile" and not s["grounded"])
        )
        can_vault = s["grounded"] or (s["airJumpCount"] == 0 and s["vy"] < -0.5)
        if early and can_vault and not blocked and room > 3.0:
            self.last = t
            if (
                not s["enemyCount"]
                and s["grounded"]
                and k
                and agent.g.current
                and agent.g.current.inside(x + 1.75 * k, -0.2)
                and code in (1, 2)
            ):
                self.drift = (t, k, agent.g.current)
            return 3 + axis(k), "vault_" + role, gap, True
        if gap <= 6 and s["dashReady"] and t - self.spent.get(uid, -99) > 26:
            travel = agent.stride.heading or s["facing"]
            span = min(2.66, s["rays"][side(travel)] - 0.34)
            end = x + span * travel
            valid = any(
                p.kind in (1, 2) and p.inside(end, -0.25) and -0.35 < s["footY"] - p.y < 3.4
                for p in agent.g.nodes
            )
            if span > 0.65 and valid and agent.g.price(end, s["footY"], t) < 3:
                self.last = t
                self.until = t + 12
                self.spent[uid] = t
                return 6 + axis(travel), "dash_" + role, gap, True
        if gap <= 6 and can_vault and not blocked and room > 2.6 and gap >= 3:
            self.last = t
            return 3 + axis(k), "rise_" + role, gap, True
        if 12 <= code <= 14 and gap <= 13:
            return code % 3, "save_floor_dash", gap, False
