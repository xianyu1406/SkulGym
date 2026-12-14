"""Reporting-only partitions. No labels here can be used by any online policy."""

from common55 import *
from score55 import measures
import statistics


def number(v, k):
    return float(v.get(k) or 0)


def stats(rows):
    def total(metric):
        return sum(number(r, metric) for r in rows)

    def mean(values):
        return round(statistics.mean(values), 4) if values else None

    good = [q for q in rows if number(q, "success")]
    return dict(
        n=len(rows),
        completed=len(good),
        different_seeds=len({q["seed"] for q in rows}),
        start_states=len({q["start_signature"] for q in rows}),
        encounter_states=len({q["first_signature"] for q in rows if q["first_signature"]}),
        unique_sets=len({q["composition"] for q in rows}),
        offered=total("offer"),
        eligible=total("eligible"),
        received=total("received"),
        both=total("both"),
        gear_offers=total("gear_offer"),
        picked=total("gear_ok"),
        retained=total("retained"),
        cash=total("coin_ok"),
        heads=total("skipped_head"),
        invalid=total("invalid_character"),
        timeout=sum(q["terminal"] == "timeout" for q in rows),
        stuck=total("stuck"),
        died=total("died"),
        total_loss=total("loss"),
        total_heal=total("heal"),
        post_loss=total("post_death_loss"),
        mean_exit=mean([number(r, "exit_hp") for r in good]),
        mean_all=mean([number(r, "end_hp") for r in rows]),
        exit_or_zero=mean([number(r, "hp_per_assignment") for r in rows]),
        target70=sum(number(r, "exit_hp") >= 70 for r in rows),
        target85=sum(number(r, "exit_hp") >= 85 for r in rows),
        p50=statistics.median([number(r, "completion") for r in good]) if good else None,
        p95=round(float(np.percentile([number(r, "completion") for r in good], 95)), 2)
        if good
        else None,
        worst_hp=max(number(r, "loss") for r in rows),
        max_stall=max(number(r, "longest_gap") for r in rows),
        actor_outputs=total("network"),
        unchanged=total("same_key"),
        decisions=total("decisions"),
        interrupted=total("interrupts"),
        resumed=total("resumed"),
        replanned=total("replanned"),
        holds=total("holds"),
        failed_landings=total("failed_landings"),
        air_or_steering=total("nav_over"),
        unknown_hp=total("unknown"),
    )


def pair_stats(block, unit):
    # One unit per natural ingress or per held-out geometry family.
    units = [v for _, v in group(block, unit)]
    rows = []
    for k in ("exits", "joint", "saved", "hp", "paired_hp"):
        arrays = [[float(q[k]) for q in r if q[k] != ""] for r in units]
        diffs = [statistics.mean(v) for v in arrays if v]
        pos = sum(x > 0 for x in diffs)
        neg = sum(x < 0 for x in diffs)
        m = pos + neg
        prob = min(1.0, 2 * sum(math.comb(m, j) for j in range(min(pos, neg) + 1)) / 2**m)
        rows.append(
            dict(
                unit=unit,
                metric=k,
                n=len(diffs),
                wins=pos,
                ties=len(diffs) - m,
                losses=neg,
                mean=round(statistics.mean(diffs), 4) if diffs else None,
                p=round(prob, 6),
            )
        )
    return rows


def secondary(dest):
    raw = csvread(dest / "rooms.csv")
    a = [q for q in raw if q["level"] == "1" and not q["phase"].startswith("D")]
    dev = [q for q in raw if q["phase"].startswith("D")]
    known_initial = {q["start_signature"] for q in dev}
    known_enemy = {q["composition"] for q in dev}
    old = {t["map"] for t in csvread(OUT / "previous-seeds.csv")}
    trained = {"CarleonRecruit", "CarleonArcher", "Ent"}
    # Rollout templates included only ground formations with up to four individuals.
    order = read(OUT / "learning/train.json")
    species = {1: "Ent", 2: "CarleonRecruit", 3: "CarleonArcher"}
    train_sets = {"+".join(sorted(species[q["family"]] for q in row["actors"])) for row in order}
    seen_new = {r["seed"] for r in csvread(OUT / "previous-seeds.csv")}
    extra = []
    for r in a:
        label = (
            "known"
            if r["map_exposure"] == "development"
            else "scan_only"
            if r["room"] in old
            else "never_recorded"
        )
        r["family"] = label
        r["new_seed"] = int(r["seed"] not in seen_new)
        r["new_start"] = int(r["start_signature"] not in known_initial)
        r["new_composition"] = int(r["composition"] not in known_enemy and bool(r["composition"]))
        r["new_train_peak"] = int(r["largest"] not in train_sets and bool(r["largest"]))
        r["new_train_species"] = int(
            bool(r["composition"]) and not set(r["composition"].split("+")) <= trained
        )
        extra.append(
            {
                k: r[k]
                for k in (
                    "phase",
                    "id",
                    "arm",
                    "seed",
                    "room",
                    "family",
                    "new_seed",
                    "new_start",
                    "first_signature",
                    "start_signature",
                    "composition",
                    "new_composition",
                    "largest",
                    "new_train_peak",
                    "new_train_species",
                    "success",
                )
            }
        )
    csvout(dest / "exposure.csv", extra)
    levels = []
    for facet in (
        "family",
        "new_seed",
        "new_start",
        "new_composition",
        "new_train_peak",
        "new_train_species",
        "initial_count",
    ):
        for k, v in group(a, "phase", "arm", facet):
            levels.append(
                dict(phase=k["phase"], arm=k["arm"], dimension=facet, value=k[facet]) | stats(v)
            )
    csvout(dest / "exposure-summary.csv", levels)
    csvout(dest / "health.csv", [k | stats(v) for k, v in group(a, "phase", "arm")])
    csvout(dest / "family.csv", [k | stats(v) for k, v in group(a, "phase", "start", "arm")])
    pairs = csvread(dest / "paired.csv")
    tests = []
    for k, v in group(pairs, "phase", "arm"):
        for unit in ["seed", "start"]:
            tests.extend(k | r for r in pair_stats(v, unit))
    if tests:
        csvout(dest / "signs.csv", tests)
    sources = csvread(dest / "contacts.csv")
    profiles = []
    for tag, rows in group(sources, "phase", "room", "actor", "channel"):
        damaging = [r for r in rows if number(r, "hp") > 0]
        repeats = [r for r in damaging if r["repeated_after"]]
        profiles.append(
            tag
            | dict(
                contact=len(rows),
                hits=len(damaging),
                hp=sum(number(v, "hp") for v in damaging),
                repeated=len(repeats),
                repeated_hp=sum(number(v, "hp") for v in repeats),
                near_prior=sum(number(v, "return_distance") <= 1.2 for v in repeats),
                ready_hp=sum(number(v, "hp") for v in damaging if number(v, "dash_cd") == 0),
                airborne=sum(v["grounded"] == "False" for v in damaging),
            )
        )
    csvout(dest / "hazards.csv", profiles)
    # Explicitly separate actors that were allowed to open a reward from actual receipts.
    csvout(
        dest / "rewards.csv",
        [
            {
                k: r[k]
                for k in (
                    "phase",
                    "id",
                    "arm",
                    "level",
                    "room",
                    "start_items",
                    "end_items",
                    "object",
                    "offer",
                    "eligible",
                    "offer_at",
                    "claim",
                    "gear_offer",
                    "gear_at",
                    "selected",
                    "gear_input",
                    "gear",
                    "gear_gain",
                    "retained",
                    "gold_gain_tick",
                    "gold_net",
                    "received",
                    "skipped_head",
                    "reward_grade",
                    "invalid_character",
                    "raw_exit",
                    "success",
                    "both",
                    "door_tick",
                    "loaded",
                    "restored",
                )
            }
            for r in raw
        ],
    )
    taxonomy = []
    for q in raw:
        reason = q["failure"]
        if reason == "pass" and number(q, "eligible") and not number(q, "both"):
            reason = "reward_effect"
        if reason == "pass" and number(q, "stuck"):
            reason = "delay"
        if reason == "pass" and not number(q, "loss"):
            continue
        if reason == "pass":
            reason = "unattributed_damage" if number(q, "unknown") else "damage"
        taxonomy.append(
            dict(
                phase=q["phase"],
                id=q["id"],
                arm=q["arm"],
                level=q["level"],
                room=q["room"],
                class_name=reason,
                stage=q["result"],
                loss=q["loss"],
                unknown=q["unknown"],
                last_active=q["last_kill"],
                gap=q["longest_gap"],
                stall_at=q["stall_at"],
                wrong_form=q["first_character_change"],
                retries=q["failed_landings"],
                offer=q["object"],
                got=q["reward_grade"],
                loaded=q["loaded"],
            )
        )
    csvout(dest / "cases.csv", taxonomy)
    incoming = csvread(dest / "contacts.csv")
    from attribution55 import annotate

    annotate(a, dest, incoming)
    csvout(
        dest / "damage.csv",
        [
            k
            | dict(
                contacts=len(v),
                lost=sum(number(q, "hp") for q in v),
                hurt=sum(number(q, "hp") > 0 for q in v),
                evaded=sum(q["evade"] == "True" for q in v),
                cooldown=sum(number(q, "hp") for q in v if number(q, "dash_cd") > 0),
            )
            for k, v in group(incoming, "phase", "arm", "actor")
        ],
    )
    index = {(q["phase"], q["id"]): q for q in a}
    comparison = []
    for q in a:
        if q["phase"] != "K1":
            continue
        prior = index["K", q["id"]]
        assert q["arm"] == prior["arm"] and q["seed"] == prior["seed"]
        comparison.append(
            dict(
                id=q["id"],
                room=q["room"],
                arm=q["arm"],
                seed=q["seed"],
                old_status=prior["result"],
                current=q["result"],
                prior_exit=prior["success"],
                exit=q["success"],
                prior_loss=prior["loss"],
                loss=q["loss"],
                old_reward=prior["reward_grade"],
                current_reward=q["reward_grade"],
            )
        )
    if comparison:
        csvout(dest / "revision.csv", comparison)


def build(dest):
    from score55 import aggregate
    from replay55 import render

    aggregate(dest)
    secondary(dest)
    render(dest)


if __name__ == "__main__":
    build(OUT / "results")
