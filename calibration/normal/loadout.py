"""Marginal inventory estimates for a visible offer. No quality tier, room,
seed, future loot, or unseen price is a feature. Every term is a prior or
a statistic of already completed actions, never a change to the live game.
"""

from collections import Counter
from valuation import SETS, BASE_VALUES, tag
from math import log1p
from offer_readout import Catalogue
from pathlib import Path
import json
from functools import lru_cache


@lru_cache(maxsize=1)
def effects():
    return json.loads(
        (Path(__file__).resolve().parents[2] / "configs/normal/effect01.json").read_text(
            encoding="utf8"
        )
    )["named"]


# Relative weights for the observed starter. Untyped or uncertain
# items retain an explicit low-confidence prior. No item quality/tier table.
OFFENSE = {
    "BasicCarleonSword": (0.30, 0),
    "BasicCarleonStaff": (0, 0.30),
    "GiantAxe": (0.40, 0),
    "ExecutionAxe": (0.50, 0),
    "ToxicPendant": (0.20, 0),
    "ThornPauldron": (0.12, 0),
    "HatredStone": (0, 0.55),
    "HextechCogwheel": (0, 0.2),
    "AttendantsPauldron": (0.35, 0),
    "TheRing": (0.40, 0.40),
    "ElderEntsGratitude": (0.5, 0.5),
}
HEALTH = {"DimLightDarkQuartz": 25, "ResentmentStone": 30, "TheRing": 50, "GoldenIncenseBurner": 35}
NORMAL = {
    "JagamonsThorn": 3,
    "RingOfGust": 14,
    "OldCross": 4.5,
    "KendoStick": 9,
    "BerserkersGlove": 10,
    "TheRing": 7,
}
SKILL = {"MagesNecklace": 9, "RitualStaff": 5, "PrayerOfGrace": 6, "BoneSandglass": 6}
GUARD = {
    "BasicCarleonArmor": 23,
    "DeterminationOfKnight": 20,
    "KnightsDetermination": 20,
    "ElderEntsGratitude": 19,
    "RejuvenatingRoot": 11,
    "WarriorsPauldrons": 13,
    "WindArmor": 3,
}
PAIR_VALUE = {"revenge": 63, "fortress": 24, "relic": 6, "antique": 15}


class Build:
    def __init__(self, offense=False, catalogue=None, measured=False):
        self.measured = measured
        self.offense = offense
        self.cards = Catalogue(catalogue) if catalogue else None
        self.attacks = Counter()
        self.elapsed = 0
        self.hurt = 0.0
        self.incoming = 0
        self.total_spent = 0
        self.sword_start = None
        self.costs = []
        self.closed = set()

    def room_to_spend(self, s):
        return (
            self.measured
            and s["hp"] >= 0.79 * s["maxHp"]
            and s["hp"] >= 128
            and len(self.family("revenge") & set(s["items"])) >= 2
        )

    def family(self, key):
        known = SETS[key][0]
        return self.cards.group(known, key) if self.cards else known

    def offer_data(self, item):
        return self.cards.items.get(item, {}).get("stats", {}) if self.cards else {}

    def verified_item(self, name):
        return name in BASE_VALUES or bool(
            self.cards and name in self.cards.proven and name not in self.cards.uncertain
        )

    def quote(self, s):
        if self.costs:
            return min(2100, max(410, round(sum(self.costs[-3:]) / len(self.costs[-3:]) * 1.13)))
        return 550 if len(s["items"]) < 4 else 860 if len(s["items"]) < 7 else 1160

    def observe_sale(self, previous, s):
        spent = previous["gold"] - s["gold"]
        self.total_spent += max(0, spent)
        if "GoldenSword" in s["items"] and "GoldenSword" not in previous["items"]:
            self.sword_start = self.total_spent
        if spent > 0 and s["items"] != previous["items"]:
            self.costs.append(spent)

    def update(self, s, ev):
        if s["blocked"] or not s["enemyCount"]:
            return
        self.elapsed += max(0.0, s["dt"])
        self.hurt += ev["ledger"]["damage"]
        self.incoming += int(bool(ev["ledger"]["damage"]))
        for q in ev.get("outgoing", ()):
            if q["origin"] == "unassigned":
                continue
            mode = q["tag"] if q["origin"] == "direct" else q["origin"]
            self.attacks[mode] += q["debit"]

    def factors(self, s):
        basic = self.attacks["Basic"] + self.attacks["BasicAttack"]
        skills = self.attacks["Skill"] + self.attacks["Quintessence"]
        phys = (basic + 260) / (basic + skills + 400)
        fraction = max(0.0, min(1.0, s["hp"] / max(1, s["maxHp"])))
        pressure = min(1.0, (self.hurt + 65) / (self.elapsed + 90))
        u = min(1.0, (4 * (self.incoming + 5)) / (self.elapsed + 35))
        return dict(
            physical=phys,
            magic=1 - phys,
            hp=fraction,
            deficit=1 - fraction,
            pressure=pressure,
            hit_uptime=u,
            capacity=s["maxHp"],
            hp_items=sum(
                self.offer_data(name).get("vitality", HEALTH.get(name, 0)) for name in s["items"]
            ),
            cap_pair=len(self.family("antique") & set(s["items"])) >= 2,
        )

    def resilient_pair(self, s, item):
        """Whether a visible offer completes a recovery pair at survivable
        HP. A low margin still prioritizes immediate food. No hidden prices.
        """
        owned = set(s["items"])
        family = self.family("revenge")
        if len(owned & family) != 1 or item in owned or item not in family:
            return False
        if len(s["items"]) >= 9:
            return False
        ratio = s["hp"] / max(1, s["maxHp"])
        protected = len(owned & self.family("fortress")) >= 2 or s["shield"] >= 8
        hp_gain = self.offer_data(item).get("vitality", HEALTH.get(item, 0))
        capacity = s["maxHp"] + hp_gain
        health = capacity * ratio
        threat = (self.hurt + 45) / (max(0, self.elapsed) + 80)
        reserve = (31 if protected else 43) + min(12, 6 * threat)
        if hp_gain <= 0 or ratio < 0.31 or health < reserve:
            return False
        return self.offer(item, s, self.quote(s))["gain"] > 36

    def evaluate(self, bag, x):
        held = set(bag)
        cap = sum(self.offer_data(item).get("vitality", HEALTH.get(item, 0)) for item in bag)
        direct = 0.0
        magical = 0.0
        normal = 0.0
        skills = 0.0
        protection = 0.0
        prior = 0.0
        synergy = 0.0
        procs = 0.0
        for item in bag:
            w, m = OFFENSE.get(item, (0.0, 0.0))
            if self.offense:
                if item == "ElderEntsGratitude":
                    # The shielded bonus is temporary; model only a fraction of
                    # continuous exposure and no future barrier refresh.
                    weight = 50 / (50 + 220 * max(0.35, x["pressure"]))
                    if len(held & self.family("revenge")) >= 2 and x["hp"] >= 0.64:
                        weight = min(0.10, weight)
                    w *= weight
                    m *= weight
                if item == "GoldenSword":
                    accrued = (
                        (self.total_spent - self.sword_start) if self.sword_start is not None else 0
                    )
                    w = min(0.7, 0.18 + max(0, accrued) / 10000)
                if item == "RitualStaff":
                    m = 0.5
                if self.measured and item in effects():
                    procs += min(0.55, effects()[item]["ratio"])
                elif item == "Afterimage":
                    normal += 24 * (0.78 + 0.42 * x["magic"])
                if item == "AccelerationSword":
                    normal += 6
                if item == "JagamonsThorn":
                    normal += 7
                if item == "MagesNecklace":
                    skills += 11
                if item == "BerserkersGlove":
                    normal += x["deficit"] * 20
            if self.cards:
                stats = self.offer_data(item)
                w = stats["physical"] / 100 if "physical" in stats else w
                m = stats["magic"] / 100 if "magic" in stats else m
                # Passive attack-speed / critical chance and skill availability.
                # Existing estimates keep their trigger weights unless the text
                # shows an unqualified permanent modifier.
                if "per_step" in stats:
                    pair = len(held & self.family("antique")) >= 2
                    effective = (
                        x["capacity"]
                        + (cap - x["hp_items"])
                        + 35 * (int(pair) - int(x["cap_pair"]))
                    )
                    w += (
                        min(
                            stats["phys_limit"],
                            max(0, effective) // stats["step_hp"] * stats["per_step"],
                        )
                        / 100
                    )
                if item not in NORMAL:
                    normal += 0.40 * stats.get("speed", 0)
                if item not in SKILL:
                    skills += 0.18 * stats.get("cooldown", 0)
                normal += 0.43 * stats.get("crit", 0) + 0.08 * stats.get("critical_damage", 0)
                if item not in GUARD:
                    protection += 1.45 * stats.get("defense", 0)
            direct += w
            magical += m * (x["hit_uptime"] if item == "HatredStone" else 1.0)
            normal += NORMAL.get(item, 0) * (1 + x["deficit"] if item == "BerserkersGlove" else 1)
            skills += SKILL.get(item, 0)
            protection += GUARD.get(item, 0) * (
                0.37 if self.offense and item == "ElderEntsGratitude" else 1.0
            )
            if item == "JagamonsThorn" and held & {
                "ThornPauldron",
                "ThornyPauldrons",
            }:
                normal += 5
            known = any(item in group for group in (OFFENSE, HEALTH, NORMAL, SKILL, GUARD)) or (
                self.offense and item in ("GoldenSword", "Afterimage", "AccelerationSword")
            )
            weight = 0.22 if known else 0.86
            if self.offense and item in ("ElderEntsGratitude", "ElderEntsGratitude_2"):
                weight = 0.075
            prior += BASE_VALUES.get(item, 3.0) * weight
        for key, (items, _) in SETS.items():
            count = len(self.family(key) & held)
            if count >= 2:
                synergy += PAIR_VALUE[key]
            elif count == 1:
                synergy += 7.0 if key == "revenge" else 2.0
        # Diminishing returns of additive attack. These estimates never
        # change character stats and do not count any form of rarity.
        coefficient = 62
        if self.offense:
            arms = {"GiantAxe", "ExecutionAxe", "GoldenSword", "KendoStick", "AccelerationSword"}
            artifact = {"RitualStaff", "HatredStone"}
            if self.cards:
                arms = self.cards.group(arms, "arms")
                artifact = self.cards.group(artifact, "artifact")
            if len(held & arms) >= 2:
                direct += 0.45
            if len(held & artifact) >= 2:
                magical += 0.45
            coefficient = 90 if len(held & self.family("revenge")) >= 2 else 74
        sustained = self.measured and len(self.family("revenge") & held) >= 2
        if sustained:
            coefficient = 126
            if len(self.family("antique") & held) >= 2 and cap > 92:
                synergy -= 8
        force = coefficient * (log1p(direct) * x["physical"] + log1p(magical) * x["magic"])
        trigger = normal * (0.4 + x["physical"]) + skills * (0.45 + x["magic"])
        if self.measured:
            # Estimate the incremental channel relative to paid basic
            # damage. It receives no credit from unlinked effects.
            trigger += (126 if sustained else 100) * log1p(procs) * (0.33 + x["physical"])
            if sustained and cap > 84:
                cap = 84 + 0.36 * (cap - 84)
        survival = (protection + 65 * log1p(cap / 100)) * (
            0.97 + 0.24 * x["pressure"] + 0.25 * x["deficit"]
        )
        return dict(
            attack=force, trigger=trigger, survival=survival, combination=synergy, prior=prior
        )

    def offer(self, item, s, price=0):
        return max(self.alternatives(item, s, price), key=lambda q: q["gain"])

    def alternatives(self, item, s, price=0):
        bag = list(s["items"])
        x = self.factors(s)
        current = self.evaluate(bag, x)
        base = sum(current.values())
        options = []
        for index in range(len(bag)) if len(bag) >= 9 else [-1]:
            check = bag[:]
            if index < 0:
                check.append(item)
                old = ""
            else:
                old = check[index]
                check[index] = item
            before = self.evaluate([a for j, a in enumerate(bag) if j != index], x)
            lost = base - sum(before.values())
            after = self.evaluate(check, x)
            raw = sum(after.values()) - base
            expected_fee = price * (
                0.005 + 0.006 * x["deficit"] + 0.006 * (s["gold"] - price < 500)
            )
            # The opportunity cost of a shop purchase has no bearing on free drops.
            if self.offense and s["gold"] >= 2.5 * price and x["hp"] >= 0.63:
                expected_fee *= 0.6
            if (
                self.room_to_spend(s)
                and price > 0
                and after["attack"] + after["trigger"] - current["attack"] - current["trigger"]
                >= 15
            ):
                expected_fee *= 0.38
            utility = raw - expected_fee
            options.append(
                dict(
                    item=item,
                    slot=index,
                    remove=old,
                    gain=round(utility, 3),
                    item_delta=round(raw, 3),
                    removal_cost=round(lost, 3),
                    estimated_fee_penalty=round(expected_fee, 3),
                    components={k: round(after[k] - current[k], 3) for k in after},
                    mix={k: round(v, 3) for k, v in x.items()},
                )
            )
        return options
