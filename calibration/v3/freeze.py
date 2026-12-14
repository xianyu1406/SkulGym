"""Before running the new blind, pin both source code and the complete input plans."""

from datetime import datetime

from data import CFG, OUT, PLANS, ROOT, digest, read, write


def check_split():
    groups = {}
    for tag in ("fit", "extra", "natural", "held", "loose", "blind", "turn"):
        for item in read(PLANS / (tag + ".json")):
            if item["split"] == "scout":
                continue
            seq = item["keys"].copy()
            while seq and not seq[-1]:
                seq.pop()
            # Identical input in a different map is a different interaction.
            scene = (
                "entry"
                if item.get("scene", "entry") == "entry"
                else ("archer" if item.get("seed") == 6 else "ent")
            )
            split = item["split"].removeprefix("turn_")
            key = (scene, tuple(seq))
            if groups.setdefault(key, split) != split:
                raise ValueError(f"cross-split duplicate {item['name']}")
    return len(groups)


def files():
    chosen = [
        ROOT / "src/skulgym" / f
        for f in (
            "env.py",
            "kernels.py",
            "layout.py",
            "config.py",
            "battle.py",
            "combat.py",
            "replay.py",
        )
    ]
    chosen.extend(sorted((ROOT / "native/src").glob("*.rs")))
    chosen.extend(sorted(CFG.glob("*.json")))
    chosen.extend(
        [PLANS / f for f in ("fit.py", "eval_combat.py", "keys.py", "data.py", "movement.py")]
    )
    chosen.extend(
        PLANS / (s + ".json") for s in ("fit", "extra", "held", "loose", "natural", "turn", "blind")
    )
    chosen.extend(
        [
            ROOT / "calibration/controls.py",
            ROOT / "calibration/live/combat.py",
            ROOT / "calibration/live/bridge/Telemetry.cs",
        ]
    )
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in chosen}


def verify():
    data = read(OUT / "freeze.json")
    current = files()
    if current != data["files"]:
        raise ValueError([p for p, v in data["files"].items() if current.get(p) != v])
    assert data["groups"] == check_split()
    return data


if __name__ == "__main__":
    if (OUT / "blind").exists() or (OUT / "freeze.json").exists():
        raise FileExistsError("blind run or freeze already exists")
    write(
        OUT / "freeze.json",
        dict(frozen=datetime.now().astimezone().isoformat(), files=files(), groups=check_split()),
    )
    print("locked", verify()["groups"])
