"""Local ranking of the currently displayed equipment.
Priors are policy inputs only, never applied to game resources or outcome accounting.
See docs/Chapter1-equipment.md for public references and uncertain identifier mappings.
"""

from collections import Counter

# Qualitative utility points. No level naming, room count, or unseen stock.
BASE_VALUES = {
    "DimLightDarkQuartz": 30.0,
    "BasicCarleonArmor": 27.0,
    "KnightsDetermination": 20.0,
    "DeterminationOfKnight": 29.0,
    "ResentmentStone": 22.0,
    "TheRing": 47.0,
    "RejuvenatingRoot": 17.0,
    "ElderEntsGratitude": 37.0,
    "ElderEntsGratitude_2": 24.0,
    "GnomeEarthSpirit": 14.0,
    "TimeofSage": 16.0,
    "AttendantsPauldron": 20.0,
    "PrincesBox": 18.0,
    "AncestorsBracelet": 14.0,
    "ManatechGravityGenerator": 17.0,
    "ExecutionAxe": 17.0,
    "FightersBelt": 12.0,
    "VampiresTooth": 14.0,
    "BerserkersGlove": 17.0,
    "GiantAxe": 18.0,
    "BasicCarleonSword": 20.0,
    "BasicCarleonStaff": 5.0,
    "ToxicPendant": 13.0,
    "RageClaw": 12.0,
    "DecayedHeart": 11.0,
    "HatredStone": 8.0,
    "SymbolOfToughness": 8.0,
    "MagesNecklace": 11.0,
    "ClericsVeil": 12.0,
    "RitualStaff": 8.0,
    "OldCross": 5.0,
    "WarriorsPauldrons": 14.0,
    "WindArmor": 7.0,
    "HuntersBoot": 5.0,
    "BasicCarleonBow": 7.0,
    "CowardlyCloak": -3.0,
    "KendoStick": 10.0,
    "RingOfGust": 9.0,
    "MedalOfCarleon": 1.0,
    "GoldenIncenseBurner": 28.0,
    "GoldenWhip": 8.0,
    "BrokenDagger": 4.0,
    "JagamonsThorn": 18.0,
    "DeathShadowSpirit": 7.0,
    "Afterimage": 14.0,
    "GoldenSword": 18.0,
    "AccelerationSword": 11.0,
    "AncientCenser": 9.0,
    "AttendantsNecklace": 12.0,
}
SETS = {
    "revenge": (
        {
            "DimLightDarkQuartz",
            "HatredStone",
            "DecayedHeart",
            "BerserkersGlove",
            "KnightsDetermination",
            "GoldenWhip",
            "RejuvenatingRoot",
            "DeterminationOfKnight",
        },
        42.0,
    ),
    "fortress": (
        {
            "BasicCarleonArmor",
            "GnomeEarthSpirit",
            "AttendantsPauldron",
            "WarriorsPauldrons",
            "SymbolOfToughness",
            "WindArmor",
            "KnightsDetermination",
            "DeterminationOfKnight",
        },
        17.0,
    ),
    "antique": (
        {
            "DimLightDarkQuartz",
            "CowardlyCloak",
            "GoldenIncenseBurner",
            "LuxuryMug",
            "AttendantsNecklace",
        },
        14.0,
    ),
    "relic": ({"OldCross", "ClericsVeil", "PrayerOfGrace"}, 6.0),
}


def tag(o):
    parts = o["name"].split("/")
    return parts[1] if len(parts) > 2 else ""


def market_score(o, s, candidates):
    wanted = tag(o)
    owned = set(s["items"])
    adjacent = {
        tag(k) for k in candidates if abs(k["y"] - o["y"]) < 0.20 and abs(k["x"] - o["x"]) < 8.45
    }
    bonus = BASE_VALUES.get(wanted, 3.0)
    for group, (members, value) in SETS.items():
        if wanted not in members:
            continue
        active = len(owned & members)
        if active == 1:
            bonus += value
        elif not active and len(adjacent & members) >= 2 and s["gold"] >= 920:
            bonus += value * 0.58
    return min(48, bonus)


def safe_offer(o, s, book):
    item = tag(o)
    if not book.build or item in book.checkout.refused or not book.build.verified_item(item):
        return False
    gold = (o.get("posted") or {}).get("price", book.build.quote(s))
    if s["gold"] < gold:
        return False
    offer = book.build.offer(item, s, gold)
    if s["gold"] < gold + 320:
        if (
            not book.build.room_to_spend(s)
            or offer["components"]["attack"] + offer["components"]["trigger"] < 15
        ):
            return False
    return offer["gain"] >= 8


def reserve_inventory(s, book, rack, objects, options):
    """Return an offer only when the real merchant and prompt are present.
    Budget and opportunity are remeasured after each actual purchase."""
    is_market = next(
        (
            o
            for o in objects
            if o["category"] == "CollectorReroll" and o["active"] and o["interactive"]
        ),
        None,
    )
    if not is_market or not book.scoring:
        return options
    possible = [k for k in options if k[1]["purchase"] == "item"]
    other = [k for k in options if k[1]["purchase"] != "item"]
    bag = set(s["items"])
    money = s["gold"]
    if book.last_refresh is not None and book.free_ticks - book.last_refresh < 24:
        return []
    if any(o["purchase"] == "food" for _, o in other):
        defence = (
            book.build.family("revenge") if getattr(book, "build", None) else SETS["revenge"][0]
        )
        best = [
            (score, v)
            for score, v in possible
            if tag(v) in defence
            and tag(v) not in bag
            and (
                s["hp"] > 0.5 * s["maxHp"]
                or getattr(book, "build", None)
                and book.build.resilient_pair(s, tag(v))
            )
        ]
        if best and (
            (len(bag & defence) == 1)
            or (
                s["hp"]
                >= s["maxHp"]
                * (0.57 if any(tag(v) in SETS["fortress"][0] for _, v in best) else 0.71)
                and len(bag & defence) == 0
                and money < 1080
            )
        ):
            return best
        return other

    def value(r):
        if "offer" in r:
            return r["offer"]["gain"]
        return market_score(r, s, rack)

    score = max([value(q) for _, q in possible] + [-100])
    rev = book.build.family("revenge") if getattr(book, "build", None) else SETS["revenge"][0]
    shield = book.build.family("fortress") if getattr(book, "build", None) else SETS["fortress"][0]
    count = len(bag & rev)
    missing = count < 2
    may_complete = any(
        (tag(v) in rev and missing) or (tag(v) in shield and len(bag & shield) < 2)
        for _, v in possible
    )
    # Avoid filling all slots with low impact offers, and leave capacity
    # for later room prizes. Scores affect decisions, never the physical ledger.
    threshold = 2 if len(bag) < 3 else 6 if len(bag) < 5 else 12 if len(bag) < 7 else 18
    # sweep01 only improved held-out cash, not survival. Use its reserve
    # and value cutoff, keep the health safety rules from the live review.
    threshold = max(14, threshold)
    if missing and count == 1 and money < 850:
        threshold = max(threshold, 16)
    if missing and len(bag) >= 6:
        threshold += 6
    if missing and len(bag) >= 8:
        threshold = 29
    convert = bool(
        getattr(book, "convert_reserve", False)
        and getattr(book, "build", None)
        and book.build.offense
    )
    ample = (
        convert and s["hp"] >= 0.62 * s["maxHp"] and money >= max(1650, 1.9 * book.build.quote(s))
    )
    candidates = []
    for old, v in possible:
        points = value(v)
        parts = (v.get("offer") or {}).get("components", {})
        pair = parts.get("combination", 0)
        resilience = (
            parts.get("survival", 0) >= 10 and points >= 8 and money >= 1.48 * book.build.quote(s)
            if getattr(book, "build", None)
            else False
        )
        starter = bool(
            getattr(getattr(book, "build", None), "offense", False)
            and len(bag) <= 4
            and points >= 8.0
            and (parts.get("attack", 0) >= 8.0 or parts.get("trigger", 0) >= 10.0)
            and s["hp"] > 0.68 * s["maxHp"]
        )
        if (
            points < (7 if len(bag) >= 9 else threshold)
            and not (tag(v) in rev and missing)
            and not (pair >= 17 and points >= 13)
            and not resilience
            and not starter
            and not (
                ample
                and 5 <= len(bag) < 9
                and points >= 9.5
                and parts.get("attack", 0) + parts.get("trigger", 0) >= 11
            )
        ):
            continue
        extra = 16 if missing and tag(v) in rev else 0
        candidates.append((old + extra, v))
    ref = is_market["name"]
    roll = is_market | dict(purchase="refresh")
    if (
        missing
        and not may_complete
        and money >= 930
        and len(bag) < 9
        and score < 19
        and book.tried[ref] < 2
        and (book.tried[ref] == 0 or count == 1 and money >= 1450 and book.refresh_count == 1)
        and (ref not in book.sold or book.refresh_count == 1)
        and book.free_ticks < 905
    ):
        return other + [(78.0, roll)]
    # The fee for a real refresh and upcoming medicine both compete for
    # cash. One more look is justified only above a measured reserve and
    # never while a better purchase is still in sight or unconfirmed.
    if (
        ample
        and not missing
        and not candidates
        and not other
        and 6 <= len(bag) <= 9
        and money >= max(2450, 2.4 * book.build.quote(s) + 380)
        and len(rack) >= 3
        and book.refresh_count == 0
        and not book.tried[ref]
        and ref not in book.sold
        and book.free_ticks < 850
    ):
        return [(34.0, roll | dict(reserve_roll=True, quote=book.build.quote(s)))]
    return other + candidates
