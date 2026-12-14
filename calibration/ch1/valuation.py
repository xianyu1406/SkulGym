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
    "VampiresTooth": 14.0,
    "BerserkersGlove": 17.0,
    "GiantAxe": 13.0,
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
    "WarriorsPauldrons": 9.0,
    "HuntersBoot": 5.0,
    "BasicCarleonBow": 7.0,
    "CowardlyCloak": -3.0,
    "KendoStick": 10.0,
    "RingOfGust": 9.0,
    "MedalOfCarleon": 1.0,
    "GoldenIncenseBurner": 4.0,
    "GoldenWhip": 8.0,
    "BrokenDagger": 4.0,
    "JagamonsThorn": 18.0,
    "DeathShadowSpirit": 7.0,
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
        },
        31.0,
    ),
    "fortress": (
        {"BasicCarleonArmor", "WarriorsPauldrons", "SymbolOfToughness", "KnightsDetermination"},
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
