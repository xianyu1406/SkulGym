"""Causal encounter state and credit reconciliation. This module never writes
to a game object or changes the raw room, actor or wave observations.
"""

from collections import defaultdict
import math
from basech import entities, obj
from progress55 import available

PAIR = {"LeianaLongHair", "LeianaShortHair"}
FORM = "AwakenLeiana"


def additional_source(pre, events, item, parent, h):
    """A status tick is distinct from its parent projectile. Require the
    full linked effect in a single native update and pair of health drops."""
    if (
        not item
        or not parent
        or h["tag"] != "Status"
        or h["key"] != "Additional"
        or h["shot"]
        or not h["move"]
    ):
        return False
    if (
        parent["origin"] != "Quintessence"
        or parent["gear"] != item
        or parent["source"] != h["src"]
        or parent["actor"] != h["dst"]
        or parent["move"] != h["move"]
        or not parent["shot"]
    ):
        return False
    if pre.get("essence") != item or h["dst"] not in pre.get("enemyIds", ()):
        return False
    arcs = [p for p in pre.get("orbs", ()) if p["id"] == parent["shot"]]
    if len(arcs) != 1 or arcs[0]["src"] != h["src"] or arcs[0]["name"].split("(")[0] != item:
        return False
    paid = [q for q in events if q["src"] == h["src"] and q["dst"] == h["dst"]]
    if len(paid) != 8 or [q["kind"] for q in paid] != [
        "try",
        "prehp",
        "health",
        "attempt",
        "try",
        "prehp",
        "health",
        "after",
    ]:
        return False
    if not all(
        q["unity"] == pre["unityFrame"] and q["move"] == h["move"] and q["clip"] == h["clip"]
        for q in paid
    ):
        return False
    if not all(a["id"] < b["id"] for a, b in zip(paid, paid[1:])):
        return False
    if not all(
        q["shot"] == parent["shot"] and q["key"] == "Projectile" and q["tag"] == "Quintessence"
        for q in paid[:3]
    ):
        return False
    if not all(
        not q["shot"] and q["key"] == "Additional" and q["tag"] == "Status" for q in paid[3:]
    ):
        return False
    return bool(
        paid[2]["id"] == parent["health_event"]
        and paid[6]["id"] == h["id"]
        and 0 < parent["left"] == paid[2]["hp"] == paid[3]["hp"] == paid[4]["hp"] == paid[5]["hp"]
        and h["hp"] == paid[7]["hp"]
        and abs(parent["left"] - h["hp"] - h["amount"]) < 0.0001
        and abs(paid[1]["hp"] - paid[2]["hp"] - paid[2]["amount"]) < 0.0001
    )


class Credits:
    def __init__(self):
        self.summons = {}
        self.paid = set()
        self.deaths = set()
        self.activated = set()
        self.conjured = None
        self.report = defaultdict(float)

    def bind_melee_summon(self, pre, s, t, es):
        # This summon supplies no named projectile. Bind a fresh actor
        # only at a unique acknowledged activation, never by tag alone.
        item = "ManaGolem"
        if not (
            pre.get("essence") == s.get("essence") == item
            and s.get("hasEssence")
            and s.get("playerId") == pre.get("playerId")
            and pre.get("room") == s.get("room")
        ):
            self.conjured = None
            return {}
        if s.get("pressed", 0) & 1024 or s["essenceCd"] > pre["essenceCd"] + 0.5:
            self.conjured = None
            if not (
                s["held"] == 1024
                and s["pressed"] & 1024
                and pre["essenceCd"] <= 0.001
                and s["essenceCd"] > 0.9
            ):
                return {}
            starts = [
                e
                for e in es
                if e["kind"] == "start"
                and e["key"] == "[0]"
                and e["clip"] == "Intro"
                and e["tag"] == "Skill"
                and e["id"] == e["move"]
            ]
            if len(starts) != 1:
                return {}
            first = starts[0]
            self.conjured = dict(uid=first["src"], intro=first["move"], cast=None, t=t)
        p = self.conjured
        if not p:
            return {}
        uid = p["uid"]
        if (
            not uid
            or uid == s["playerId"]
            or uid in pre["enemyIds"]
            or uid in s["enemyIds"]
            or s["essenceCd"] <= 0
        ):
            self.conjured = None
            return {}
        unit = [e for e in es if e["src"] == uid]
        if not unit:
            return {}
        if any(e["unity"] != pre["unityFrame"] for e in unit) or any(
            a["id"] >= b["id"] for a, b in zip(unit, unit[1:])
        ):
            self.conjured = None
            return {}
        starts = [e for e in unit if e["kind"] == "start" and e["id"] != p["intro"]]
        if starts:
            intro = [
                e
                for e in unit
                if e["kind"] == "end"
                and e["key"] == "[0]"
                and e["clip"] == "Intro"
                and e["move"] == p["intro"]
            ]
            if (
                len(starts) != 1
                or len(intro) != 1
                or starts[0]["clip"] != "Attack"
                or starts[0]["key"] != "[1]"
                or starts[0]["move"] != starts[0]["id"]
                or starts[0]["id"] <= intro[0]["id"]
                or p["cast"] is not None
            ):
                self.conjured = None
                return {}
            p["cast"] = starts[0]["move"]
        if not p["cast"]:
            return {}
        own = [e for e in unit if e["move"] == p["cast"] and e["clip"] == "Attack"]
        if any(e["kind"] == "end" for e in own):
            self.conjured = None
        hits = {}
        sweeps = [e for e in own if e["kind"] == "cast" and e["key"] == "SweepAttack2"]
        if len(sweeps) != 1:
            return hits
        targets = {e["dst"] for e in own if e["kind"] == "health"}
        for target in targets:
            if target not in pre["enemyIds"]:
                continue
            chain = [
                e for e in own if e["dst"] == target and e["kind"] in ("try", "prehp", "health")
            ]
            if [e["kind"] for e in chain] != ["try", "prehp", "health"] or chain[0]["id"] <= sweeps[
                0
            ]["id"]:
                continue
            if all(
                e["tag"] == "Quintessence" and e["key"] == "Melee" and not e["shot"] for e in chain
            ):
                hits[chain[-1]["id"]] = p["t"]
        return hits

    def update(self, pre, s, event, t):
        player = s["playerId"]
        es = s["events"]
        conjured = (
            self.bind_melee_summon(pre, s, t, es)
            if s.get("essence") == "ManaGolem" or self.conjured
            else {}
        )
        if (
            s.get("essence")
            and s.get("essenceCd", 0) > pre.get("essenceCd", 0)
            and s.get("held", 0) & 1024
        ):
            self.activated.add(s["essence"])
        if not es:
            return set()
        # Resolve party membership before reading damage; summons can announce a
        # projectile AFTER its health callbacks on the same input.
        for q in es:
            if q["kind"] in ("cast", "fire", "start") and q["src"] != player:
                name = q["key"].split("(")[0]
                if name and name == s.get("essence") and name in self.activated:
                    self.summons[q["src"]] = ("Quintessence", name)
                elif name in s["items"]:
                    self.summons[q["src"]] = ("Item", name)
        victims = {
            q["src"] for q in es if q["kind"] == "death" and q["dead"] and q["src"] != player
        }
        stacked = defaultdict(list)
        levels = {}
        records = []
        terminal = set()
        all_terminal = set()
        for q in es:
            if q["kind"] not in ("prehp", "health") or q["dst"] == player:
                continue
            victim = q["dst"]
            source = q["src"]
            signature = (source, q["move"], q["shot"])
            after = q["hp"]
            if after is None:
                continue
            stack = stacked[victim]
            old = levels.get(victim, after)
            if stack and old > after:
                stack[-1][1] += old - after
                stack[-1][2] = after
            levels[victim] = after
            if q["kind"] == "prehp":
                stack.append([signature, 0.0, after])
                continue
            if not stack or stack[-1][0] != signature:
                stack.clear()
                continue
            _, value, left = stack.pop()
            if value <= 0 or q["amount"] <= 0:
                continue
            receipt = (q["id"], source, victim, q["move"], q["shot"])
            if receipt in self.paid:
                continue
            self.paid.add(receipt)
            origin = "unassigned"
            gear = ""
            if source == player:
                origin = "direct" if q["tag"] != "Item" else "Item"
            elif q["id"] in conjured:
                origin, gear = "Quintessence", "ManaGolem"
            elif source in self.summons:
                what, gear = self.summons[source]
                if q["tag"] == what and (gear in s["items"] or gear in self.activated):
                    origin = what
            if (
                origin == "unassigned"
                and records
                and additional_source(pre, es, s.get("essence"), records[-1], q)
            ):
                origin, gear = "linked_status", s["essence"]
            if left == 0 and victim in victims:
                all_terminal.add(victim)
                if origin != "unassigned":
                    terminal.add(victim)
            self.report[origin] += value
            records.append(
                dict(
                    actor=victim,
                    source=source,
                    health_event=q["id"],
                    move=q["move"],
                    shot=q["shot"],
                    tag=q["tag"],
                    origin=origin,
                    gear=gear,
                    debit=value,
                    left=left,
                )
            )
        confirmed = (victims & all_terminal) - self.deaths
        self.deaths.update(confirmed)
        if records:
            event["outgoing"] = records
        if confirmed:
            event["death_receipts"] = sorted(confirmed)
        if terminal:
            event["deaths"] = sorted(set(event["deaths"]) | terminal)
            event["unverified"] = sorted(set(event["unverified"]) - terminal)
        return confirmed


class Encounter:
    def __init__(self):
        self.ids = {}
        self.first = None
        self.wake = None
        self.replacement = None
        self.retired = None
        self.end = None
        self.evidence = None
        self.issued = None
        self.phase = "unknown"
        self.phases = []
        self.ledger = Credits()
        self.threat = False
        self.flyby = False
        self.reward = None
        self.enabled = False
        self.post = False
        self.start_hp = {}
        self.start_pos = {}
        self.activity = set()
        self.cleared = False

    def set(self, t, state):
        if self.phase != state:
            self.phases.append((t, state))
            self.phase = state

    def picture(self, s, t):
        if not set(s["enemyNames"]) & (PAIR | {FORM}):
            return
        self.enabled = True
        for a in entities(s):
            if a["kind"] in PAIR:
                self.ids[a["uid"]] = a["kind"]
            if (
                self.first
                and not self.replacement
                and a["kind"] in PAIR
                and a["uid"] != self.first["id"]
                and a["clip"].startswith("Awaken")
            ):
                self.wake = (a["uid"], t)
            if self.first and self.wake and a["kind"] == FORM and self.wake[1] < t:
                if not self.replacement:
                    self.replacement = dict(id=a["uid"], at=t)
                self.retired = self.wake[0]
        if not self.first:
            self.set(t, "paired")
        elif not self.replacement:
            self.set(t, "transform")
        elif not self.end:
            self.set(t, "awakened")

    def update(self, pre, s, t, event):
        terminal = self.ledger.update(pre, s, event, t)
        self.picture(s, t)
        if not self.enabled:
            return False
        increment = s["bossKills"] - pre["bossKills"]
        # A body-specific final receipt and a native increment must agree;
        # the source is independently classified and may remain unassigned.
        if increment > 0 and terminal:
            if not self.first and set(self.ids.values()) == PAIR and len(self.ids) == 2:
                killed = terminal & set(self.ids)
                if len(killed) == 1:
                    self.first = dict(id=next(iter(killed)), at=t, count=s["bossKills"])
                    self.set(t, "transform")
            elif (
                not self.end
                and self.replacement
                and self.replacement["id"] in terminal
                and pre["bossKills"] >= self.first["count"]
                and self.replacement["at"] < t
            ):
                self.end = dict(at=t, id=self.replacement["id"], count=s["bossKills"])
                self.set(t, "post_kill")
        if not self.end:
            return False
        pool = entities(s)
        for a in pool:
            uid = a["uid"]
            if uid != self.retired:
                continue
            key = (a["x"], a["y"])
            ref = self.start_pos.setdefault(uid, key)
            hp = self.start_hp.setdefault(uid, a["hp"])
            if (
                a["kind"] != self.ids[uid]
                or a["clip"] not in ("", "Idle", "Dead")
                or abs(key[0] - ref[0]) > 0.12
                or abs(key[1] - ref[1]) > 0.12
                or abs(a["hp"] - hp) > 0.01
            ):
                self.activity.add(uid)
        for q in s["events"]:
            if q["src"] == self.retired and q["kind"] in ("cast", "fire", "try", "sweep"):
                self.activity.add(self.retired)
        self.threat = len(pool) != s["enemyCount"] or any(
            a["hp"] > 0 and (a["uid"] != self.retired or a["uid"] in self.activity) for a in pool
        )
        self.flyby = any(
            p["src"] != s["playerId"] and p["src"] not in self.ledger.summons for p in s["orbs"]
        )
        if self.threat:
            self.post = False
            self.set(t, "new_threat")
            return True
        if self.flyby:
            self.post = False
            self.set(t, "residual_projectile")
            return True
        options = [o for o in obj(s) if available(o)]
        ch = any(o["category"] == "BossChest" for o in options)
        exit_offer = any(o["category"] == "BossGate" or o["gate"] for o in options)
        if self.reward is None and (ch or exit_offer and s["cleared"]):
            self.reward = dict(t=t, signal="chest" if ch else "chapter_door")
        self.post = bool(self.reward)
        if s["blocked"] or s["dialogue"]:
            self.set(t, "cutscene")
        elif not self.reward:
            self.set(t, "await_reward")
        elif ch:
            self.set(t, "reward")
        elif exit_offer:
            self.set(t, "exit_offered")
        else:
            self.set(t, "loot")
        return True

    def authorized(self, s):
        return bool(
            self.end
            and self.post
            and not self.threat
            and not self.flyby
            and self.reward
            and self.first
            and self.wake
            and self.replacement
            and self.first["at"]
            < self.wake[1]
            < self.replacement["at"]
            < self.end["at"]
            <= self.reward["t"]
            and set(s["enemyIds"]) <= {self.retired}
            and len(s["enemyIds"]) == s["enemyCount"]
        )

    def evidence_row(self):
        return dict(
            phase=self.phase,
            pair=self.ids,
            first=self.first,
            wake=self.wake,
            new=self.replacement,
            last=self.end,
            stage_reward=self.reward,
            phases=self.phases,
            credits=dict(self.ledger.report),
        )
