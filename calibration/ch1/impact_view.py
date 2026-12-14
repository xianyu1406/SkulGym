"""Use the signed original verdict, with a distinct outgoing accounting layer.
The original evidence file stays immutable. A discrepancy in the verdict is fatal.
"""

import json, sys, copy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive


def apply(e, change):
    assert (
        e["id"] == change["id"] and e["status"] == change["status"] and e["full"] == change["full"]
    )
    if "rooms" not in change:
        return e
    assert e["seed"] == change["seed"]
    original = e["damage_to_boss"]
    assert abs(original - change["old_boss"]) < 1.0e-4
    revised = copy.deepcopy(e)
    revised["original_outgoing"] = original
    revised["phase_damage"] = {str(k): v for k, v in change["phase"].items()}
    revised["damage_to_boss"] = change["boss"]
    revised["mid_damage"] = change["mid"]
    for r in revised["rooms"]:
        if r["chapter"] != "Chapter1":
            continue
        r["hits"] = change["rooms"].get(str(r["room"]), 0)
    if e["full"]:
        assert change["all_hits_positive"] and change["dead"] and change["mid"] > 0
        assert not change["issues"] and all(revised["phase_damage"][str(k)] > 0 for k in (0, 1))
    return revised


def revised(arc, n):
    raw = arc.read("reports-ch1/results/" + n + "/steps.json")
    key = "reports-ch1/outgoing/" + n + "/corrections.json"
    if not arc.exists(key):
        return raw
    changes = arc.read(key)
    return [apply(e, z) for e, z in zip(raw, changes, strict=True)]
