"""Post-freeze diagnostic timelines. Do not change the original outcome definitions."""

import gzip
import json
from collections import Counter

import numpy as np
from audit import csvsave
from design import OUT, write
from judge import mask_cues, read
from signals import FEATURES


def simulations(out):
    with gzip.open(out / "simulation.jsonl.gz", "rt", encoding="utf8") as stream:
        return [json.loads(line) for line in stream]


def compare_tapes(raw, sim, t):
    frames = [raw["initial"], *raw["frames"]]
    model = [sim["initial"], *sim["frames"]]
    both = list(zip(frames, model, strict=False))

    def first(test):
        return next((i for i, (a, b) in enumerate(both) if test(a, b)), None)

    result = dict(
        id=t["id"],
        name=t["name"],
        rep=t["rep"],
        policy=t["policy"],
        exam=t["exam"],
        live_n=len(frames) - 1,
        sim_n=len(model) - 1,
        live_first_hit=t["summary"]["first_hit"],
        sim_first_hit=sim["summary"]["first_hit"],
        first_cmd=first(lambda a, b: a.get("cmd", 0) != b.get("cmd", 0)),
        first_player_dx_005=first(lambda a, b: abs(a["x"] - b["x"]) > 0.05),
        first_damage_event=first(lambda a, b: bool(a.get("deal")) != bool(b.get("deal"))),
        first_enemy_cast=first(
            lambda a, b: len(a.get("enemy_casts", [])) != len(b.get("enemy_casts", []))
        ),
        first_loss=first(lambda a, b: bool(a.get("loss")) != bool(b.get("loss"))),
    )
    for k, role in enumerate(("target", "second")):
        for label, pred in (
            ("dx_005", lambda a, b: abs(a["x"] - b["x"]) > 0.05 and min(a["hp"], b["hp"]) > 0),
            ("hp", lambda a, b: a["hp"] != b["hp"]),
            ("wind", lambda a, b: a["wind"] != b["wind"]),
            ("dir", lambda a, b: a["dir"] != b["dir"] and min(a["hp"], b["hp"]) > 0),
        ):
            result[f"first_{role}_{label}"] = first(
                lambda a, b, k=k, pred=pred: pred(a["actors"][k], b["actors"][k])
            )
    for key in ("live_cmd", "sim_cmd", "largest_gap", "gap_live", "gap_sim", "logit_margin"):
        result[key] = None
    if result["first_cmd"]:
        j = result["first_cmd"] - 1
        assert j % 4 == 0
        dec = raw["decisions"][j // 4]
        result.update(live_cmd=dec["code"], sim_cmd=sim["actions"][j // 4])
        # Both old policies consume a different 14-element input.
        if t["policy"] not in ("v1", "distance"):
            x = np.array(dec["obs"])
            y = np.array(sim["observations"][j // 4])
            if t["policy"] == "no_cue":
                y = mask_cues(y)
            width = len(FEATURES)
            end = width if t["policy"] == "guard" else 2 * width
            idx = int(abs(x[:end] - y[:end]).argmax())
            result.update(
                largest_gap=("prev_" if idx >= width else "") + FEATURES[idx % width],
                gap_live=round(x[idx], 5),
                gap_sim=round(y[idx], 5),
            )
            if dec["logits"]:
                u = sorted(dec["logits"])
                result["logit_margin"] = round(u[-1] - u[-2], 5)
    return result


def paths(t, raw):
    s = t["summary"]
    frames = raw["frames"]
    previous = raw["initial"]
    watch = []
    early = []
    counter = []
    combo = []
    gets = []
    attacks = []
    cancel_attack = []
    last = ""
    for j, f in enumerate(frames, 1):
        for slot, a in enumerate(f["actors"]):
            if a["wind"] and not previous["actors"][slot]["wind"]:
                watch.append(f"{j}@{slot}")
            if a["hp"] <= 0 and previous["actors"][slot]["hp"] and previous["actors"][slot]["wind"]:
                early.append(f"{j}@{slot}")
        if f["began"] and f["began"] != 7:
            attacks.append(j)
            if f["mode"] == "AttackB":
                combo.append(j)
        if f["dash"] and last in ("AttackA", "AttackB"):
            cancel_attack.append(j)
        for _src, _serial, loss, _evaded, _immune in f["contacts"]:
            if loss:
                gets.append(j)
        last = f["mode"]
        previous = f
    for a in s["links"]:
        counter.append("target" if a[3] == t["target"] else "other")
    first = s["hits"][0] if s["hits"] else None
    valid = [a for a in s["links"] if first and first < a[0]]
    v = next((a for a in valid if a[3] == t["target"]), None) or next(
        iter(valid or s["links"]), None
    )
    label = (
        "technical"
        if not s["kill"]
        else "damage"
        if s["loss"]
        else "target_chain"
        if s["full"]
        else "other_chain"
        if s["chain_any"]
        else "preexisting_counter"
        if s["clean_counter"]
        else "evade_no_follow"
        if s["active_evade"]
        else "other_immune"
        if s["other_immunity"]
        else "unresolved"
        if s["unresolved"]
        else "dash_out"
        if s["displaced"]
        else "walk_out"
        if s["walking"]
        else "cast_miss"
        if s["attacked"]
        else "no_cast_interrupted"
        if s["interrupts"]
        else "kill_during_wind"
        if early
        else "no_cast"
    )
    return dict(
        id=t["id"],
        name=t["name"],
        exam=t["exam"],
        policy=t["policy"],
        rep=t["rep"],
        path=label,
        first=first,
        warning=v[0] if v else None,
        dash=v[1] if v else None,
        evade=v[2] if v else None,
        source=v[3] if v else None,
        instance=v[4] if v else None,
        follow=v[5] if v else None,
        kill=s["kill_frame"],
        first_loss=s["first_damage"],
        loss=s["loss"],
        target=t["target"],
        other=t["second"],
        counters=counter,
        hit_ticks=s["hits"],
        new_winds=watch,
        enemy_interrupts=s["interrupts"],
        death_during_wind=early,
        attack_starts=attacks,
        combo_B=combo,
        dash_after_attack=cancel_attack,
        hurt=gets,
        raw=t["file"],
    )


def diagnose(out, trials, raw):
    sim = simulations(out)
    diffs = []
    route = []
    edges = []
    for t, m in zip(trials, sim, strict=True):
        r = raw[t["id"]]
        diffs.append(compare_tapes(r, m, t))
        route.append(paths(t, r))
    csvsave(out / "discrepancies.csv", diffs)
    csvsave(out / "paths.csv", route)
    for label in ("probe", "check", "confirm", "edges"):
        for case in read(OUT / f"{label}-audit.json")["cases"]:
            for item in case["guard"]:
                edges.append(dict(source=label, case=case["name"], **item, file=case["file"]))
    csvsave(out / "dash.csv", edges)
    tkeys = Counter(x["path"] for x in route if x["exam"] == "fresh" and x["policy"] == "ppo")
    print("First-hit cohort", dict(tkeys))
    total = dict(
        decisions=sum(len(v["decisions"]) for v in raw.values()),
        frames=sum(len(v["frames"]) for v in raw.values()),
        active_at_start=Counter(x["exam"] for x in trials if x["summary"]["active_at_start"]),
        strict_split=tkeys,
        player_by_policy={},
    )
    for p in sorted({x["policy"] for x in trials}):
        q = [x for x in route if x["policy"] == p]
        total["player_by_policy"][p] = {
            k: sum(len(x[k]) for x in q)
            for k in ("attack_starts", "combo_B", "dash_after_attack", "hit_ticks")
        }
    write(out / "diagnostics.json", total)
