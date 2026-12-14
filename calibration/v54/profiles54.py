"""Capture-derived priors. Unobserved capabilities stay unspecified."""

from common54 import *


def build(dest):
    records = []
    timing = []
    for t in refphase("probe"):
        uid = {}
        born = {}
        for i, q in enumerate(stream(OUT / "probe" / t["file"])):
            s = q["state"]
            for o in entities(s):
                u = o["uid"]
                uid[u] = o["kind"]
                if u not in born:
                    born[u] = i
                    records.append(
                        dict(
                            trial=t["id"],
                            slot=s["enemyIds"].index(u),
                            species=o["kind"],
                            width=o["width"],
                            height=o["height"],
                            hp=o["maxhp"],
                        )
                    )
            for e in s["events"]:
                if e["src"] not in uid or e["kind"] not in ("start", "cast", "fire"):
                    continue
                key = e["src"], e["move"]
                if e["kind"] == "start":
                    born[key] = i
                if key not in born or e["kind"] == "start":
                    continue
                timing.append(
                    dict(
                        trial=t["id"],
                        species=uid[e["src"]],
                        kind=e["kind"],
                        clip=e["clip"],
                        move=e["move"],
                        dt=i - born[key],
                    )
                )
    profiles = {}
    for k, v in group(records, "species"):
        name = k["species"]
        raw = [r for r in timing if r["species"] == name]
        priors = {
            "Ent": (0.38, "walking", "contact", 1.60, 106),
            "CarleonRecruit": (0.47, "walking", "contact", 1.6, 88),
            "CarleonArcher": (0.98, "walking", "projectile", 7.1, 121),
            "ForestKeeper": (0.91, "stationary", "projectile", 7.275, 220),
        }
        prior, motion, style, reach, period = priors.get(name, (0.55, None, None, None, None))
        attacks = {}
        for tag, q in group(raw, "kind", "clip"):
            cuts = {(z["trial"], z["move"]): z["dt"] for z in q}
            attacks[tag["kind"] + "/" + tag["clip"]] = dict(
                n=len(cuts), delay=float(np.median(list(cuts.values())))
            )
        profiles[name] = dict(
            prior=prior,
            motion=motion,
            action=style,
            reach_estimate=reach,
            cycle_estimate=period,
            hp=float(np.median([x["hp"] for x in v])),
            half=float(np.median([x["width"] for x in v])) / 2,
            records=len(v),
            source="V54 probe, motion and observed ability edges. FK additionally V53 fits.",
            measured_attacks=attacks,
            confidence="limited" if attacks else "unknown",
            elite=None,
            summon=None,
            heals=None,
            control=None,
        )
    write(
        dest / "enemies.json",
        dict(
            version="5.4", profiles=profiles, unknown={"prior": 0.5, "risk": 0.5, "confidence": 0}
        ),
    )
    csvout(dest / "measurements.csv", records)
    csvout(dest / "attacks.csv", timing)
    print([(k, p["records"], p["measured_attacks"]) for k, p in profiles.items()])


if __name__ == "__main__":
    build(CFG)
