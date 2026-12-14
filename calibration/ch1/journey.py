"""Chapter-scale state machine. The controller never receives the seed, map label,
episode id, future route, stage index or allocator data. Task selection consumes
current encounters, prompts, inventory and player receipts only.
"""

from basech import *
from brain import Chosen as Brain
from progress55 import available
from travel55 import waypoint
from control55 import observed
from grade import mask
from ledger56 import account, receipt

EXIT = 98
SUBMIT = 10000 + 4096
CANCEL = 10000 + 8192
ENERGY = 10000 + 1024
SHOP_HINTS = ("shop", "merchant", "blackmarket", "restaur", "peddler")
HEAL_HINTS = ("heal", "recover", "restaur", "food", "meal", "cook", "restaurant", "lifeorb")
REWARD_HINTS = ("chest", "reward", "drop", "collect", "gold", "crystal", "pickup")
UNSUITABLE = (
    "head",
    "skull",
    "grave",
    "changeweapon",
    "swap",
    "tutorial",
    "dlc",
    "conversation",
    "upgrade",
    "restart",
    "mirror",
)


def label(v):
    # Map is never a feature. Only the component and leaf names identify interaction type.
    raw = v["name"].split("/")
    return (raw[0] + " " + raw[-1]).lower()


def contains(value, keys):
    return any(z in value for z in keys)


def category(o):
    if o["gate"]:
        return "gate"
    if o["category"] == "NpcTalk" and "/Chef/" in o["name"]:
        return "food"
    if o["category"] == "CollectorReroll":
        return "skip"
    if o["category"] == "AbilityBuffDisplay":
        return "food"
    s = label(o)
    if contains(s, UNSUITABLE):
        return "skip"
    if contains(s, HEAL_HINTS):
        return "food"
    if "essence" in s or "quintessence" in s:
        return "essence"
    if "item" in s or "equipment" in s or "gear" in s:
        return "item"
    if contains(s, SHOP_HINTS):
        return "shop"
    if contains(s, REWARD_HINTS):
        return "reward"
    return "unknown"


def inv(s):
    return dict(
        hp=s["hp"],
        cap=s["maxHp"],
        shield=s["shield"],
        items=s["items"],
        gold=s["gold"],
        bones=s["bones"],
        quartz=s["quartz"],
        essence=s.get("essence"),
        skull=s["skull"],
        actor=s["playerId"],
        dash=s["dashCd"],
        skill1=s["skill1Cd"],
        skill2=s["skill2Cd"],
        revives=s["revives"],
    )


# Whitelist the same actuator and geometry observations as the local room agent.
# Signal fields required for the real ordered damage receipts are explicitly listed.
VIEW_FIELDS = (
    "shield",
    "maxHp",
    "localSurface",
    "wallLeft",
    "wallRight",
    "ceiling",
    "skill1Ready",
    "skill2Ready",
    "skill1",
    "skill2",
    "skill1Cd",
    "skill2Cd",
    "hasLooseHead",
    "looseX",
    "looseY",
    "essence",
    "essenceReady",
    "hasEssence",
    "enemyBoxes",
    "enemyAction",
    "enemyShields",
    "dialogue",
    "rays",
    "evasion",
    "hasEvasion",
    "invulnerability",
    "actorDt",
    "pressed",
    "released",
    "held",
)


def view(s):
    public = observed(s)
    public.update({k: s[k] for k in VIEW_FIELDS if k in s})
    # Hide the owning map component in labels except the generic MapReward signal.
    labels = []
    for q in public["objectNames"]:
        parts = q.split("/")
        if len(parts) > 2 and "(Clone)" in parts[1]:
            parts[1] = "Object"
        labels.append("/".join(parts))
    public["objectNames"] = labels
    return public


def usable(s):
    return bool(
        s.get("map")
        and s.get("room", 0) > 0
        and s.get("playerId")
        and s.get("hp", 0) > 0
        and s.get("skull") == "Skul"
    )


def control(s):
    return usable(s) and not s.get("blocked") and not s.get("dialogue") and s.get("dt", 0) > 0.016


def opening(s):
    # Unlike the room-only experiment, first chamber must be the chapter entrance.
    return (
        usable(s)
        and s["frame"] == 0
        and s["room"] == 1
        and s["stage"] == s["path"] == 0
        and s["node"] in (0, 1)
        and s["map"].split("(")[0] == "Entry"
        and s["chapter"] == "Chapter1"
        and s["hp"] == s["maxHp"] == 100
        and not s["items"]
        and not s["rookie"]
        and not s["nextSkull"]
        and s["difficulty"] == -1
        and len(s["traits"]) == 12
        and not any(s["traits"])
        and all(
            s[k] == 0
            for k in ("gold", "damage", "taken", "bossKills", "kills", "revives", "shield")
        )
    )


def signature(s):
    return (s.get("chapter"), s.get("room"), s.get("map"))


def cmd(t, task, code=0, reason="wait", **data):
    return dict(t=t, task=task, base=code, code=code, nav=reason, **data)


def buttons(code):
    if code >= 10000:
        return [code, 0]
    return expand54(code)


def reply(a, b, key):
    direction = mask(key) & 3
    if direction not in (1, 2) or mask(key) != b.get("held") or not control(b):
        return False
    return bool((b["footX"] - a["footX"]) * (1 if direction == 2 else -1) > 0.025)


class Commerce:
    def __init__(self, scoring=False):
        self.scoring = scoring
        self.tried = Counter()
        self.last = None
        self.awaiting = None
        self.outcomes = []
        self.had_offer = False
        self.released = False
        self.sold = set()
        self.intent = None
        self.since = None
        self.shopping_at = None
        self.got_food = False
        self.free_ticks = 0

    def item_id(self, o):
        # Relative matching by component plus current horizontal order, no world anchors.
        return o["name"]

    def mark(self, s, t, o):
        ref = self.item_id(o)
        self.last = (t, o["category"])
        self.awaiting = (inv(s), ref, t, o.get("purchase", category(o)))
        self.intent = None
        self.tried[ref] += 1

    def observe(self, s, t):
        if self.awaiting:
            before, ref, ts, kind = self.awaiting
            now = inv(s)
            took = bool(
                now["gold"] < before["gold"]
                or now["hp"] > before["hp"]
                or now["items"] != before["items"]
                or now["essence"] != before["essence"]
            )
            if took or t - ts >= 144:
                self.outcomes.append(
                    dict(
                        kind=kind,
                        at=ts,
                        confirmed=t if took else None,
                        component=ref,
                        pre=before,
                        post=now,
                    )
                )
                if took:
                    self.sold.add(ref)
                    if kind == "food":
                        self.got_food = True
                self.awaiting = None

    def target(self, s, objects, t):
        eligible = []
        self.free_ticks += 4
        if self.shopping_at is None:
            self.shopping_at = t
        if self.awaiting and t - self.awaiting[2] < 144:
            return "settle_purchase", None
        stock = [v for v in objects if v["category"] == "DroppedGear" and available(v)]
        market = any(v["category"] == "CollectorReroll" for v in objects)
        if market and self.free_ticks > 1450:
            return None, None
        # Count only no-progress time. Walking toward a distant visible reward
        # used to consume the whole service timeout before reaching its prompt.
        if self.intent is not None:
            current = next(
                (o for o in objects if self.item_id(o) == self.intent and available(o)), None
            )
            if current:
                dist_now = abs(current["dx"]) + abs(current["dy"])
                if dist_now < self.best_remaining - 0.44:
                    self.best_remaining = dist_now
                    self.since = self.free_ticks
        if self.intent is not None and self.free_ticks - self.since > 360:
            self.tried[self.intent] = 2
            self.intent = None
        for item in objects:
            o = dict(item)
            typ = "reward" if "/MapReward/" in o["name"] else category(o)
            if not available(o) or o["gate"] or self.tried[self.item_id(o)] >= 2:
                continue
            if typ in ("skip", "unknown") or self.item_id(o) in self.sold:
                continue
            if o["category"] == "DroppedGear":
                # Only the row of displayed stock is eligible. A solitary
                # drop from a separate vendor may be a different skull.
                neighbors = [
                    v for v in stock if abs(v["y"] - o["y"]) < 0.18 and abs(v["x"] - o["x"]) < 8.4
                ]
                if not market or len(neighbors) < 3 or s["gold"] < 160:
                    continue
                typ = "item"
                o.update(y=o["y"] - 0.63, dy=o["dy"] - 0.63)
            o["purchase"] = typ
            self.had_offer = True
            if typ == "food":
                if self.got_food or s["hp"] > s["maxHp"] * 0.91 or s["gold"] < 1:
                    continue
                score = 130 * (1 - s["hp"] / s["maxHp"]) + 60
                if o["category"] == "AbilityBuffDisplay":
                    o.update(y=o["y"] - 1.0, dy=o["dy"] - 1.0)
                    score += 20
                if o["category"] == "NpcTalk" and self.tried[o["name"]] >= 1:
                    continue
            elif (
                typ == "item"
                and len(s["items"]) < 9
                and (s["hp"] > 0.5 * s["maxHp"] or self.scoring and self.got_food)
            ):
                if self.scoring and s["gold"] < 360:
                    continue
                # Use the original y before the interaction offset changes the display position.
                score = 22 + (
                    market_score(item, s, stock)
                    if self.scoring and item["category"] == "DroppedGear"
                    else 0
                )
            elif typ == "essence" and not s.get("hasEssence"):
                score = 21
            elif typ == "reward":
                score = 40
            else:
                continue
            eligible.append((score - 0.42 * abs(o["dx"]) - abs(o["dy"]), o))
        if eligible:
            target = max(
                eligible, key=lambda e: e[0] + (5 if self.item_id(e[1]) == self.intent else 0)
            )[1]
            if self.item_id(target) != self.intent:
                self.intent = self.item_id(target)
                self.best_remaining = abs(target["dx"]) + abs(target["dy"])
                self.since = self.free_ticks
            return "supply", target
        return None, None


from alternate import CycleMode
from intercept import Interceptor
from restraint import Restraint
from reserve import Reserve, Ledge
from safe_air import FlightGuard
from terrace import Terrace
from approach import Incoming
from foothold import Foothold
from descent import Descent
from horizon import Horizon
from vent import Vent
from ch1_stride import Continuity
from scoped_exit import VerticalTransfer
from exit_surface import SameDeck
from clearance import Clearance, on_long_ledge
from valuation import market_score
from rim import Rim


class Whole(CycleMode, Brain):
    """Stage-one controller plus generic noncombat objectives. Sensor only."""

    def __init__(self, mode, nets=None):
        self.options = read(Path(__file__).resolve().parents[2] / "configs/ch1/interventions.json")
        self.envelope = "entrance"
        path = Path(__file__).resolve().parents[2] / "configs/ch1/item-catalogue.json"
        self.catalogue = set(read(path)["items"]) if path.is_file() else set()
        self.supply = Commerce(self.options.get("market", False))
        self.travel_only = False
        self.spoils = None
        self.chest_at = None
        self.chest_inventory = None
        self.finish_started = None
        self.service = None
        self.last_activity = 0
        self.timed_out = Counter()
        super().__init__(mode, nets)

    def reset_area(self):
        super().reset_area()
        self.travel_only = False
        self.spoils = None
        self.chest_at = None
        self.chest_inventory = None
        self.finish_started = None
        self.service = None
        self.timed_out = Counter()
        self.advisor = "enabled"
        self.interceptor = Interceptor()
        self.restraint = Restraint()
        self.reserve = Reserve()
        self.ledge = Ledge()
        self.terrace = Terrace()
        self.incoming = Incoming()
        self.foothold = Foothold()
        self.descent = Descent()
        self.horizon = Horizon()
        self.vent = Vent()
        self.stride = Continuity()
        self.ascent = VerticalTransfer()
        self.flat = SameDeck()
        self.crossing = Clearance()
        self.pilot = None
        self.flight_guard = FlightGuard()
        self.rim = Rim()
        self.tonic = None
        self.missed_tonics = set()
        self.supply = Commerce(self.options.get("market", False))
        self.last_activity = 0

    def objective(self, s, t):
        if self.spoils:
            return "explore", self.spoils
        if not self.travel_only:
            if s["cleared"] and self.wave.zero is not None and not s["enemyCount"]:
                drops = [
                    a for a in obj(s) if a["category"] == "AdventurerGearReward" and available(a)
                ]
                if drops and self.tries["reward"] < 5:
                    return "reward", min(drops, key=lambda q: abs(q["dx"]) + abs(q["dy"]))
            if self.claimed == "AdventurerGearReward" and self.claim_tick is not None:
                if t - self.claim_tick < 110:
                    return "opening", None
                # Only equipment with observed item receipts is considered here.
                # The other world drops may be a skull.
                if (
                    not self.picked
                    and len(s["items"]) < 9
                    and t - self.claim_tick < 500
                    and self.tries["gear"] < 3
                ):
                    gear = [
                        a
                        for a in obj(s)
                        if a["category"] == "DroppedGear"
                        and available(a)
                        and a["name"].split("/")[1] in self.catalogue
                    ]
                    if gear:
                        target = min(gear, key=lambda a: abs(a["dx"]) + abs(a["dy"]))
                        return "gear", target | dict(y=target["y"] - 0.84, dy=target["dy"] - 0.84)
            if (
                s["cleared"]
                and self.wave.zero is not None
                and s["hp"] < self.cap_seen - 3
                and t - self.wave.zero < 520
            ):
                drinks = [
                    q
                    for q in obj(s)
                    if q["category"] == "Potion"
                    and "heal" in q["name"].lower()
                    and available(q)
                    and abs(q["dy"]) <= 4.9
                ]
                if self.tonic and t - self.tonic[0] > 122:
                    self.missed_tonics.add(self.tonic[1])
                    self.tonic = None
                drinks = [
                    q for q in drinks if (round(q["x"]), round(q["y"])) not in self.missed_tonics
                ]
                if drinks:
                    pick = min(drinks, key=lambda q: abs(q["dx"]) + 1.6 * abs(q["dy"]))
                    if abs(pick["dx"]) + 0.75 * abs(pick["dy"]) <= 7.8:
                        if self.tonic is None:
                            self.tonic = (t, (round(pick["x"]), round(pick["y"])))
                        return "explore", pick | dict(y=pick["y"] - 0.4, dy=pick["dy"] - 0.4)
            return super().objective(s, t)
        objects = list(obj(s))
        if self.service:
            task, focus = self.service
            if task:
                return "explore" if focus else task, focus
        doors = [o for o in objects if o["gate"] and available(o)]
        if doors:

            def price(q):
                return (
                    abs(q["dx"])
                    + 1.4 * abs(q["dy"])
                    + self.g.price(q["x"], q["y"], t) * 2.5
                    - 1.5 * q["popup"]
                    + 8 * self.timed_out[q["category"]]
                )

            valid = [q for q in doors if t >= self.ignored.get(round(q["x"], 1), -1)] or doors
            selected = min(valid, key=price)
            if (
                not selected["popup"]
                and abs(selected["dx"]) < 0.65
                and abs(selected["dy"]) < 1.25
                and s["grounded"]
            ):
                tag = round(selected["x"], 1)
                self.no_prompt[tag] += 1
                if self.no_prompt[tag] >= 4 and len(doors) > 1:
                    self.no_prompt[tag] = 0
                    self.ignored[tag] = t + 220
                    selected = min((o for o in doors if o != selected), key=price)
            return "exit", selected
        goals = [o for o in objects if o["gate"]]
        if goals:
            return "explore", min(goals, key=lambda o: abs(o["dx"]) + abs(o["dy"]))
        return "waiting", None

    def tick(self, b, s, t):
        out = super().tick(b, s, t)
        self.flight_guard.observe(s, t, out["ledger"], self.seen)
        self.stride.receipt(s, t, out)
        if self.options.get("approach"):
            for hit in out["ledger"]["contacts"]:
                self.incoming.last[hit["uid"]] = t
        return out

    def route_to(self, s, t, o, known):
        if self.options.get("front") and not self.travel_only and self.envelope == "combat":
            selected = self.horizon.sample(s, t, self.g, o, known, self)
            if selected:
                self.corridor.fallback_tick = t
                self.pilot = selected[0].row()
                return selected
        return super().route_to(s, t, o, known)

    def mission(self, s, t):
        self.pilot = None
        d = super().mission(s, t)
        if self.pilot:
            d["frontier"] = self.pilot
        if self.travel_only and self.envelope == "special" and self.options.get("ascent"):
            if self.options.get("lip") and self.ascent.flight is None:
                go = self.crossing.maneuver(s, t, d, self.g, d.get("object"), self)
                if go:
                    d.update(base=go[0], nav=go[1], crossing=dict(self.crossing.flight or {}))
                    return d
            command = self.ascent.guide(s, t, d, self, d.get("object"))
            if command:
                d.update(
                    base=command[0],
                    nav=command[1],
                    steps=self.ascent.choices,
                    step_request=dict(self.ascent.flight) if self.ascent.flight else None,
                )
                return d
        if (
            self.envelope == "combat"
            and not self.travel_only
            and self.options.get("preserve_route")
        ):
            flat = self.flat.route(s, t, d, self)
            if flat:
                d.update(base=flat[0], nav=flat[1])
                return d
        if self.envelope == "combat" and not self.travel_only:
            near = any(
                q["hp"] >= 1 and abs(q["dx"]) < 3.2 and abs(q["dy"]) < 1.48 for q in entities(s)
            )
            if self.options.get("hazard_exit") and (
                (d["task"] == "explore" and s["enemyCount"] == 0)
                or (self.options.get("pit") and d["task"] == "fight" and not near)
            ):
                escape = self.flight_guard.recovery(s, t, self)
                if escape:
                    d.update(base=escape[0], nav=escape[1])
                    return d
            if self.options.get("vent"):
                lip = self.vent.correct(s, t, d, d.get("object"), self)
                if lip:
                    self.flight_guard.floor_plan = None
                    d.update(nav=lip[1], base=lip[0], opening=dict(self.vent.proposal))
                    return d
            safety = self.flight_guard.steer(s, t, self) if self.options["air_limits"] else None
            if safety and d.get("task") in ("explore", "fight"):
                d.update(base=safety[0], nav=safety[1])
                return d
            if self.options["terrace"]:
                sample = self.terrace.advance(s, t, d, d.get("object"), self.g)
                if sample:
                    d.update(base=sample[0], nav=sample[1])
                    return d
        if not self.travel_only and d["task"] in ("explore", "fight") and self.envelope == "combat":
            o = d.get("object") or next((v for v in entities(s) if v["uid"] == d.get("slot")), None)
            close = any(
                v["maxhp"] >= 1 and abs(v["dx"]) < 4.0 and abs(v["dy"]) < 1.55 for v in entities(s)
            )
            if o and not close:
                if self.options.get("lip"):
                    go = self.crossing.maneuver(s, t, d, self.g, o, self)
                    if go:
                        d.update(base=go[0], nav=go[1], crossing=dict(self.crossing.flight or {}))
                        return d
                    if t - self.f.last_damage > 122 and d["task"] == "fight":
                        walk = on_long_ledge(s, t, self.g, o)
                        if walk:
                            d.update(base=walk[0], nav=walk[1])
                            return d
                if self.options.get("descent") and not (
                    self.corridor.detour
                    and self.corridor.detour[-1] == "over"
                    and t < self.corridor.detour[4]
                    and abs(o["dx"]) > 6.0
                ):
                    lower = self.descent.act(s, t, d, o, self)
                    if lower:
                        d.update(base=lower[0], nav=lower[1])
                        return d
                if self.options["ledge"] and d["task"] == "fight" and not self.rim.pending:
                    nudge = self.ledge.nudge(s, t, d, o, self)
                    if nudge:
                        d.update(base=nudge[0], nav=nudge[1])
                        return d
                if not self.rim.pending:
                    self.rim.inspect(s, self.g, t, o["dx"], o["dy"])
                action = self.rim.motion(s, t, self.g, d["task"])
                if action:
                    d.update(
                        base=action[0],
                        nav=action[1],
                        rim=self.rim.pending.copy() if self.rim.pending else None,
                    )
        return d

    def defend(self, s, t, d):
        if self.envelope == "mid" and d.get("task") == "fight":
            return self.interceptor.defend(s, t, d, self)
        initial = super().defend(s, t, d)
        if self.envelope == "combat":
            vote = self.restraint.pick(s, t, d, self, initial)
            if self.options["reserve"]:
                vote = self.reserve.action(s, t, d, self, vote)
            if self.options["air_limits"]:
                vote = self.flight_guard.choose(s, t, d, self, vote)
            if self.options.get("approach"):
                vote = self.incoming.choose(s, t, d, self, vote)
            if self.options.get("foothold"):
                vote = self.foothold.choose(s, t, d, self, vote)
            if self.options.get("stride"):
                vote = self.stride.act(s, t, d, self, vote)
            return vote
        return initial

    def aftermath(self, s, t):
        v = view(s)
        self.travel_only = True
        if self.finish_started is not None:
            return cmd(t, "transition", 0, "chapter_fade")
        objs = [q for q in obj(v) if available(q)]
        chests = [q for q in objs if q["category"] == "BossChest"]
        doors = [q for q in objs if q["category"] == "BossGate"]
        loot = [q for q in objs if q["category"] == "DroppedGear"]
        closest = lambda opts: min(opts, key=lambda q: abs(q["dx"]) + 1.2 * abs(q["dy"]))
        focus = None
        if chests:
            focus = closest(chests)
        elif self.chest_at is not None and t - self.chest_at < 198 and not loot:
            return cmd(t, "spoils", 0, "opening")
        elif (
            self.chest_at is not None
            and loot
            and len(s["items"]) < 9
            and len(s["items"]) == self.chest_inventory
            and t - self.chest_at < 670
        ):
            focus = closest([a for a in loot if a["popup"]] or loot)
            focus = focus | dict(y=focus["y"] - 0.90, dy=focus["dy"] - 0.90)
        elif (
            self.chest_at
            and t - self.chest_at < 360
            and any(a["category"] == "Potion" for a in objs)
            and s["hp"] < s["maxHp"]
        ):
            focus = closest([a for a in objs if a["category"] == "Potion"])
        elif doors:
            focus = closest(doors)
            associated = [
                o
                for o in objs
                if o["category"] == "InteractionInvoker"
                and o["popup"]
                and abs(o["x"] - focus["x"]) < 1
                and abs(o["y"] - focus["y"]) < 1
            ]
            if not focus["popup"] and associated:
                focus = closest(associated)
            elif not focus["popup"] and abs(focus["dx"]) < 4 and s["grounded"]:
                # The sign is mounted above the actual walking surface.
                return cmd(
                    t,
                    "approach_gate",
                    1 if focus["dx"] < -0.14 else 2 if focus["dx"] > 0.14 else 0,
                    "line_up",
                    object=focus,
                )
        if focus is None:
            return cmd(t, "spoils", 0, "await_prompt")
        if focus["popup"] and s["grounded"]:
            if t - self.last_use < 14:
                return cmd(t, "spoils", 0, "release")
            self.last_use = t
            if focus["category"] in ("InteractionInvoker", "BossGate"):
                self.finish_started = t
            if focus["category"] == "BossChest":
                self.chest_at = t
                self.chest_inventory = len(s["items"])
            return cmd(
                t,
                "exit" if focus["category"] == "BossGate" else "spoils",
                98,
                "use_reward",
                object=focus,
            )
        self.spoils = focus
        try:
            d = self.act(v, t)
            dx = focus["dx"]
            direction = 1 if dx < 0 else 2
            if abs(dx) > 4 and s["rays"][8 if dx < 0 else 0] > 3.6 and s["grounded"]:
                d["code"] = direction + (
                    6
                    if s["dashReady"] and s["motionClip"] != "Dash" and s["facing"] * dx > 0
                    else 0
                )
                d["nav"] = "to_reward"
            return d
        finally:
            self.spoils = None

    def current(self, s, t, kind, free):
        self.travel_only = free
        self.envelope = kind
        self.service = None
        public = view(s)
        if free:
            candidates = list(obj(public))
            if kind in ("shop", "special", "reward"):
                self.service = self.supply.target(public, candidates, t)
                locked_prizes = [
                    u for u in candidates if "/MapReward/" in u["name"] and available(u)
                ]
                locked = not any(q["gate"] and available(q) for q in candidates)
                if kind == "reward" and locked and locked_prizes:
                    prize = min(locked_prizes, key=lambda q: abs(q["dx"]) + abs(q["dy"]))
                    if self.supply.last and t - self.supply.last[0] < 22:
                        return cmd(t, "opening", 0, "check_prize")
                    self.service = ("supply", prize | dict(purchase="reward"))
                action, what = self.service
                if (
                    action
                    and what
                    and (
                        what["popup"]
                        or what["category"] == "AbilityBuffDisplay"
                        and abs(what["dx"]) < 0.48
                        and abs(what["dy"]) < 0.65
                        and not any(o["popup"] for o in candidates)
                    )
                    and s["grounded"]
                    and not any(
                        v["name"] != what["name"]
                        and v["popup"]
                        and available(v)
                        and (
                            category(v) == "skip"
                            or (v["category"] == "DroppedGear" and what.get("purchase") == "reward")
                        )
                        for v in candidates
                    )
                ):
                    self.supply.mark(s, t, what)
                    return cmd(t, action, 98, "use_prompt", object=what, stage=kind)
        d = self.act(public, t)
        if free and d.get("task") == "explore" and d.get("object"):
            obj0 = d["object"]
            sign = 1 if obj0["dx"] > 0 else -1
            # Long open corridor underneath a shelf. Clear its horizontal
            # extent before choosing a change of altitude.
            if (
                abs(obj0["dx"]) > 14
                and s["rays"][0 if sign > 0 else 8] > 3
                and abs(obj0["dy"]) < 10
                and s["grounded"]
                and self.g.current
                and self.g.current.inside(s["footX"] + sign * 1.8)
                and d["nav"]
                not in ("rise", "pad", "approach_pad", "bridge", "drop", "fall", "to_hatch")
                and not (d["nav"] == "setup" and self.g.current.kind == 2)
            ):
                direction = 2 if sign == 1 else 1
                if (
                    s["dashReady"]
                    and s["motionClip"] != "Dash"
                    and s["facing"] == sign
                    and s["rays"][0 if sign > 0 else 8] > 4
                ):
                    direction += 6
                d.update(code=direction, nav="corridor")
        if (
            free
            and d.get("task") in ("occluded", "wave", "waiting")
            and any(a["gate"] and available(a) for a in obj(public))
        ):
            task, o = self.objective(public, t)
            if o and task == "exit":
                if o["popup"] and s["grounded"]:
                    return cmd(t, "exit", 98, "visible_gate", object=o)
                code, nav = (
                    self.motion.explore(public, t, o)
                    if s["grounded"]
                    else self.motion.steer(public, t, o)
                )
                return cmd(t, task, code, nav, object=o)
        return d


class Zone:
    def __init__(self, s, t):
        self.start = t
        self.index = s["room"]
        self.chapter = s["chapter"]
        self.label = s["map"]
        self.stage = s["stage"]
        self.node = s["node"]
        self.path = s["path"]
        self.entry = inv(s)
        self.roles = []
        self.mode = "unknown"
        self.names = {}
        self.first_live = None
        self.first_enemy = None
        self.output = 0
        self.last_hit = None
        self.killed = set()
        self.zero = None
        self.end = t
        self.stop = None
        self.lost = 0
        self.gain = 0
        self.absorbed = 0
        self.last_exit = None
        self.observed = 0
        self.counts = Counter()
        self.objects = set()
        self.shop = False
        self.combat = False
        self.allowed = False
        self.mid = False
        self.boss = False
        self.responses = []
        self.last_seen = None

    def sense(self, s, t, entry, info):
        self.observed += 1
        self.end = t
        self.last_seen = inv(s)
        if self.first_live is None and control(s):
            self.first_live = t
        self.names.update(dict(zip(s["enemyIds"], s["enemyNames"])))
        others = list(obj(s))
        self.objects.update(v["category"] for v in others)
        if not self.shop:
            self.shop = any(
                contains(label(o), SHOP_HINTS)
                or o["category"] in ("CollectorReroll", "AbilityBuffDisplay")
                for o in others
            )
        self.mid |= bool(set(s["enemyNames"]) & set(info.get("mid", []))) or bool(
            not s["cleared"]
            and any(a["kind"] == "Unspecified" and 350 < a["maxhp"] < 2800 for a in entities(s))
        )
        self.boss |= bool(set(s["enemyNames"]) & set(info.get("boss", [])))
        valid = any(a["gate"] and available(a) for a in others)
        hostile = any(
            q["hp"] > 0
            and not (
                q["kind"] == "Unspecified"
                and (q["maxhp"] < 1 or q["maxhp"] >= 2999)
                and s["cleared"]
            )
            for q in entities(s)
        )
        if hostile:
            self.combat = True
        if hostile and self.first_enemy is None:
            self.first_enemy = t
        if s["cleared"] and not s["enemyCount"]:
            if self.zero is None:
                self.zero = t
        elif not s["cleared"] or hostile:
            self.zero = None
        reward = any("/MapReward/" in o["name"] and available(o) for o in others)
        if self.boss:
            self.mode = "boss"
        elif self.mid:
            self.mode = "mid"
        elif self.combat:
            self.mode = "combat"
        elif entry:
            self.mode = "entrance"
        elif self.shop:
            self.mode = "shop"
        elif reward:
            self.mode = "reward"
        elif valid or any(available(o) for o in others):
            self.mode = "special"
        else:
            self.mode = "unknown"
        self.allowed = bool(
            (not self.combat and (entry or self.shop or valid or reward)) and not hostile
        )
        if not self.roles or self.roles[-1][1] != self.mode:
            self.roles.append((t, self.mode))

    def record(self, r, t):
        self.lost += r["ledger"]["damage"]
        self.gain += r["ledger"]["heal"]
        self.absorbed += r["ledger"]["shield"]
        self.killed.update(r.get("deaths", []))
        for hit in r.get("hits", []):
            if hit[0] in self.names and hit[1] > 0:
                self.output += hit[1]
                self.last_hit = t
        self.end = t

    def report(self):
        return dict(
            start=self.start,
            end=self.end,
            room=self.index,
            chapter=self.chapter,
            map=self.label,
            stage=self.stage,
            node=self.node,
            path=self.path,
            first_control=self.first_live,
            kind=self.mode,
            history=self.roles,
            combat=self.combat,
            mid=self.mid,
            boss=self.boss,
            started_fight=self.first_enemy,
            output=self.output,
            last_hit=self.last_hit,
            actor_types=list(self.names.values()),
            killed=sorted(self.killed),
            zero=self.zero,
            entry=self.entry,
            last=self.last_seen,
            loss=self.lost,
            heal=self.gain,
            shield=self.absorbed,
            exit=self.last_exit,
            objects=sorted(self.objects),
            duration=self.end - self.start,
            controls=self.responses,
            actions=dict(self.counts),
        )
