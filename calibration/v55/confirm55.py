"""Freeze the paired recovery recheck and a separate set of extra families before observing them."""

from registration_surface55 import *


def fresh():
    # Family names and seeds are used only to build the assignment sheet.
    # Exclude even rooms where earlier V5.5 tests only entered during the hand-off.
    seen = {
        q["map"]
        for p in ("D0", "D1", "D2", "D3", "K", "K1", "S1", "T1", "P0", "P1", "P2")
        for r in trials(p)
        for q in [r, *r.get("loads", [])]
    }
    keys = []
    pool = reserves()
    for family in ("09(Clone)", "21(Clone)", "34(Clone)"):
        assert family not in seen
        keys.extend((z, family) for z in pool[family][:5])
    assert len(keys) == 15
    plan = design(keys, ["near"])
    random.Random(556377).shuffle(plan)
    return plan


def confirm():
    register(
        "N",
        same("S1"),
        "Same 20 S1 initial assignments with nearest target. Post-exposure comparison only, not new blind data.",
    )
    register(
        "F",
        fresh(),
        "First V5.5 active trials in three additional previously unplayed families. Earlier passive records may exist. One candidate only, five seeds per family. No tuning or reruns.",
    )
    register(
        "L",
        same("T1"),
        "Same ten T1 chains. Count all assignments, preserve resources. Exploratory only.",
    )


if __name__ == "__main__":
    confirm()
