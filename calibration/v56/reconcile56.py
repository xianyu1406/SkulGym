"""Apply transparent reporting correction, without changing frozen scoring or selection code.

The post-entry control probe may replace a neutral action after the risk layer has
already returned. Only interventions actually initiated by the risk layer count.
"""

from common56 import *


def correct(tabs, dest):
    per_room = Counter()
    per_trial = Counter()
    edits = []
    for q in tabs["intents"]:
        changed = q["before"] != q["after"]
        probe = q["nav"] == "move_probe" and changed
        q["probe_change"] = int(probe)
        q["risk_change"] = int(changed and not probe)
        if not probe:
            continue
        assert q["intervention"] == "none"
        per_room[q["phase"], q["id"], q["level"]] += 1
        per_trial[q["phase"], q["id"]] += 1
        edits.append(
            {
                k: q[k]
                for k in (
                    "phase",
                    "id",
                    "arm",
                    "level",
                    "t",
                    "task",
                    "nav",
                    "before",
                    "after",
                    "received",
                )
            }
        )
    if edits:
        csvout(dest / "control-probes.csv", edits)
    for r in tabs["rooms"]:
        count = per_room[r["phase"], r["id"], r["level"]]
        r["probe_changes"] = count
        r["interventions"] -= count
    for r in tabs["episodes"]:
        count = per_trial[r["phase"], r["id"]]
        r["probe_changes"] = count
        r["interventions"] -= count
        if r["arm"] in ("A", "B"):
            assert r["interventions"] == 0
    for grouping in ["overall", "families"]:
        for r in tabs[grouping]:
            count = sum(
                e["probe_changes"]
                for e in tabs["episodes"]
                if e["phase"] == r["phase"]
                and e["arm"] == r["arm"]
                and ("start" not in r or r["start"] == e["start"])
            )
            r["probe_changes"] = count
            r["interventions"] -= count
    assert sum(e["risk_change"] for e in tabs["intents"]) == sum(
        t["interventions"] for t in tabs["episodes"]
    )
    for name in ("intents", "rooms", "episodes", "overall", "families"):
        csvout(dest / (name + ".csv"), tabs[name])
    print("Control probes accounted for separately:", len(edits), flush=True)
