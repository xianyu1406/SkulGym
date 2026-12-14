"""Build reproducible exposure, action-cost and candidate selection evidence."""

import gzip, csv
from collections import Counter
from statistics import median
from common511 import OUT, CFG, ROOT, read, write, rows, csvread, csvout
from tables511 import metrics


def classify_incidents(folder, records, gaps):
    matrix = {(r["stage"], r["id"]): r for r in gaps}
    ref = {(r["stage"], int(r["id"])): r for r in csvread(folder / "simulated-failures.csv")}
    out = []
    for r in records:
        if r["domain"] != "live":
            continue
        key = r["stage"], r["id"]
        delta = matrix.get(key, {})
        sim = ref.get(key, {})
        if r["clean"] and key not in ref:
            continue
        tag = (
            "technical"
            if r["technical"]
            else "both"
            if r["loss"] and sim
            else "live_only"
            if r["loss"]
            else "sim_only"
        )
        out.append(
            dict(
                stage=key[0],
                id=key[1],
                arm=r["arm"],
                name=r["name"],
                rep=r["rep"],
                lead=r["lead"],
                label=tag,
                live_start_cd=r.get("opening_cd"),
                sim_class=sim.get("class", "no_corresponding_sim_loss"),
                sim_higher_safe=sim.get("high_safe"),
                sim_lower_safe=sim.get("low_safe"),
                sim_walk_safe=sim.get("movement_safe"),
                live_first=r.get("first_hurt"),
                sim_first=delta.get("sim_first_hurt"),
                fixed_first=delta.get("fixed_first_hurt"),
                live_loss=r["loss"],
                sim_loss=delta.get("sim_loss"),
                fixed_loss=delta.get("fixed_loss"),
                first_cmd=delta.get("first_cmd"),
                first_wind=delta.get("first_wind"),
                first_lock=delta.get("first_face"),
                post_loss=r["post_loss"],
                recorded_prefix_loss=r.get("prefix_loss"),
                source=r.get("file"),
                status=r["status"],
            )
        )
    csvout(folder / "incident-map.csv", out)


def pairing(folder, records):
    # An observed change of outcome is separated from the simulation's potential explanations.
    timing = {}
    rows_out = []
    pair_dist = []
    early = []
    arm_keys = []
    for r in records:
        if r["domain"] != "live":
            continue
        if r["stage"] == "timing":
            timing[r["name"], r["arm"], r["rep"], r["lead"]] = r
    for (_, arm, _, lead), r in timing.items():
        if lead == 0:
            continue
        x = timing[r["name"], arm, r["rep"], 0]
        pairs = dict(
            name=r["name"], rep=r["rep"], arm=arm, lead=lead, original=x["id"], earlier=r["id"]
        )
        assert r["limit"] - lead == x["limit"]
        for k in (
            "opening_cd",
            "frames",
            "aligned_end",
            "loss",
            "early_loss",
            "move_in_cd",
            "cd_rejected",
            "dash_starts",
            "clean",
            "kill",
            "technical",
            "active",
            "post_loss",
        ):
            pairs["original_" + k] = x[k]
            pairs["early_" + k] = r[k]
        pairs["reduced"] = x["loss"] - r["loss"]
        early.append(pairs)
    csvout(folder / "lead-pairs.csv", early)
    for phase in ("timing", "exam"):
        q = [r for r in records if r["stage"] == phase and r["domain"] == "live"]
        for y in q:
            if y["arm"] == "active":
                continue
            x = next(
                (
                    t
                    for t in q
                    if t["arm"] == "active" and all(t[k] == y[k] for k in ("name", "rep", "lead"))
                ),
                None,
            )
            if not x or x["technical"] or y["technical"]:
                continue
            sample = dict(
                phase=phase,
                name=x["name"],
                rep=x["rep"],
                arm=y["arm"],
                lead=x["lead"],
                active_trial=x["id"],
                peer_trial=y["id"],
                same_open=x["slot"] == y["slot"],
                cd_gap=x["opening_cd"] - y["opening_cd"],
                player_face_gap=x["face"] != y["face"],
                outcome_gap=x["loss"] - y["loss"],
                frames_gap=x["frames"] - y["frames"],
            )
            for k in (0, 1):
                for suffix in ("dx", "dir", "phase", "hp", "wind"):
                    col = f"actor{k}_" + suffix
                    sample["a_" + col] = x[col]
                    sample["b_" + col] = y[col]
            pair_dist.append(sample)
    csvout(folder / "observed-pairs.csv", pair_dist)


def switches(folder):
    data = csvread(folder / "effects.csv")
    output = []
    for phase in ("old-primary", "old-pressure", "timing", "exam"):
        for change in ("same", "direction", "category"):
            sub = [q for q in data if q["phase"] == phase and q["change_type"] == change]
            if not sub:
                continue
            r = dict(
                phase=phase,
                type=change,
                n=len(sub),
                keep=sum(q["preferred"] == "keep" for q in sub),
                tie=sum(q["preferred"] == "tie" for q in sub),
                swap=sum(q["preferred"] == "swap" for q in sub),
                delayed=sum(q["first_key_delta"] not in ("", "0") for q in sub),
                no_command_effect=sum(q["first_key_delta"] == "" for q in sub),
            )
            for k in ("4", "8", "16"):
                r["different_state_" + k] = sum(t["state_diff_" + k] == "True" for t in sub)
            for k in (
                "loss_4",
                "loss_8",
                "loss_16",
                "damage_4",
                "damage_8",
                "damage_16",
                "loss",
                "frames",
                "miss",
            ):
                r["change_if_held_" + k] = sum(
                    int(v["keep_" + k]) - int(v["swap_" + k]) for v in sub
                )
            output.append(r)
    csvout(folder / "switch-intervals.csv", output)
    # Associate later attack onsets by observation, not by assumed acceptance of the last request.
    with gzip.open(folder / "actions.csv.gz", "rt", encoding="utf-8-sig") as f:
        rows_a = list(csv.DictReader(f))
    roll = []
    for stage, cohort, domain, lead, arm in sorted(
        {(q["stage"], q["cohort"], q["domain"], q["lead"], q["arm"]) for q in rows_a}
    ):
        q = [
            r
            for r in rows_a
            if (r["stage"], r["cohort"], r["domain"], r["lead"], r["arm"])
            == (stage, cohort, domain, lead, arm)
        ]
        active = [r for r in q if r["event"] == "active"]
        roll.append(
            dict(
                stage=stage,
                cohort=cohort,
                domain=domain,
                lead=lead,
                arm=arm,
                n=len(q),
                active=len(active),
                suppressed=sum(r["veto"] == "True" for r in q),
                same=sum(r["change_type"] == "same" for r in active),
                direction=sum(r["change_type"] == "direction" for r in active),
                category=sum(r["change_type"] == "class" for r in active),
                during_cooldown=sum(int(r["cd_before"]) > 0 for r in q),
                dash_declined=sum(r["dash_rejected"] == "True" for r in q),
                movement_edits=sum(r["movement_override"] == "True" for r in q),
                multi=sum(r["next_multi"] == "True" for r in active),
                next_selected=sum(r["next_selected"] == "True" for r in active),
            )
        )
    csvout(folder / "action-counts.csv", roll)


def origin(folder):
    # All matches stay in the denominator. Separate decision-point witnesses from physical feasibility.
    reference = csvread(OUT / "review/before-hit.csv")
    assert len(reference) == 19 and sum(r["changed"] == "1" for r in reference) == 1
    starters = csvread(folder / "legacy-starts.csv")
    assert int(starters[0]["a_0_phase"]) == 37 and starters[0]["b_0_wind"] == "False"
    p = next(
        x for x in csvread(folder / "legacy-commands.csv") if x["id"] == "202" and x["time"] == "0"
    )
    assert p["expanded"] == "[8, 0, 0, 0]" and p["dash"] == "False" and p["cd"] == "20"
    c = csvread(folder / "failure-classes.csv")
    assert not any(int(r["priority_safe"]) and not int(r["control_safe"]) for r in c)
    return True
