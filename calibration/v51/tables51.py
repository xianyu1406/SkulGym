"""Assignment and matched-start estimands. One observation per physical opening for grouped comparisons."""

import math
from collections import Counter, defaultdict
from statistics import median
import numpy as np
from common51 import OUT, CFG, read, write, csvout, csvread, POLICIES, sha

NAMES = dict(
    near="固定近端",
    far="固定远端",
    nearest_live="实时最近",
    low_hp="低血量优先",
    warning="威胁优先",
    opening="仅开局学习",
    active="主动选敌",
    guard="主动防御规则",
    idle="无防御",
    hold_active="同权重仅开局",
    cost_active="同权重加迟滞",
)
EXAMS = {
    "handover": "接战专项",
    "blind": "主盲测",
    "pressure": "独立压力组",
    "lead": "提前 16 帧",
    "idle": "无防御风险检查",
}
KEYS = (
    "kill clean alive loss by360 exchange early_loss post_loss external miss casts attack_A attack_B attack_requests attack_starts "
    "dash_requests dash_starts ineffective multi multi_damage active opportunities changed unchanged rapid_return ineffective_return "
    "category_change forced latest_danger danger_pass contacts enemy_casts missing_frames technical health_drops"
).split()


def record(t, tape, domain, stage):
    s = t["summary"]
    init = tape.get("initial", {})
    obs = init.get("actors", [])
    slot = t.get("slot", 0)
    near = t.get("near", 0)
    frames = tape.get("frames", [])
    decisions = tape.get("decisions", [])
    initial = decisions[0] if decisions else None
    base = {
        k: t.get(k)
        for k in (
            "id",
            "name",
            "rep",
            "hash",
            "seed",
            "group",
            "lead",
            "cohort",
            "policy",
            "slot",
            "near",
            "prefix_loss",
            "ids",
            "file",
            "sha256",
            "reason",
        )
    }
    base.update(domain=domain, stage=stage, arm=t.get("arm", t["policy"]), **s)
    base.update(
        decisions=len(decisions),
        far_first=int(bool(initial) and slot != near),
        opening_effect=int(bool(initial) and initial["changes_key"]),
        first_gap=None,
        first_hurt=next((j for j, f in enumerate(frames, 1) if f["loss"]), None),
        first_hit=next((j for j, f in enumerate(frames, 1) if any(f["dealt"])), None),
        simultaneous=sum(min(f["dealt"]) > 0 for f in frames),
        no_cast_clean=s["clean"] and not s["enemy_casts"],
        both_wind=bool(obs and all(e["wind"] for e in obs)),
        opening_cd=round(init["cd"] * 42) if init else None,
        opposite=bool(obs and (obs[0]["x"] - init["x"]) * (obs[1]["x"] - init["x"]) < 0),
        survival_pressure=int(s["survivor_wind"] is True),
        pressure_pass=int(s["survivor_wind"] is True and s["post_loss"] == 0 and s["kill"]),
        switch_with_no_key=sum(c["active"] and not c["changes_key"] for c in decisions),
        active_episode=s["active"] > 0,
        action_effect_episode=s["changed"] > 0,
        scene=init.get("world", {}).get("map", "05(Clone)"),
        start_count=init.get("world", {}).get("enemy_count"),
    )
    if obs:
        base.update(
            start_x=init["x"],
            face=init["face"],
            start_hp=init["hp"],
            first_gap=abs(obs[0]["x"] - obs[1]["x"]),
            low_chosen=bool(obs[slot]["hp"] <= obs[1 - slot]["hp"]),
            unequal=obs[0]["hp"] != obs[1]["hp"],
        )
        for a, r in enumerate(obs):
            base.update(
                {f"actor{a}_{k}": r[k] for k in ("id", "x", "hp", "dir", "wind", "phase", "seq")}
            )
    return base


def pct(values, p):
    return round(float(np.percentile(values, p)), 4) if values else None


def stats(d):
    valid = [r for r in d if not r["technical"]]
    won = [r for r in valid if r["kill"]]
    n = len(d)
    nv = len(valid)
    v = {key: sum((x[key] or 0) for x in d) for key in KEYS}
    times = [x["frames"] for x in won]
    v.update(
        n=n,
        valid=nv,
        physical=len({r["name"] for r in d}),
        win_valid=sum(t["kill"] for t in valid),
        clean_valid=sum(t["clean"] for t in valid),
        median=pct(times, 50),
        p95=pct(times, 95),
        mean=round(sum(times) / len(times), 4) if times else None,
        world_median=pct([t["frames"] - t["lead"] for t in won], 50),
        worst=max((t["loss"] for t in valid), default=None),
        hurt=sum(t["loss"] > 0 for t in valid),
        post_hurt=sum(t["post_loss"] > 0 for t in valid),
        pre_loss=sum(t.get("prefix_loss") or 0 for t in d),
        timed_out=sum(t["status"] == "timeout" for t in d),
        pre_failed=sum(t["status"] == "invalid_start" for t in d),
        forced_win=sum(t["kill"] and t["forced"] for t in d),
        no_cast_clean=sum(t["no_cast_clean"] for t in d),
        pressure_all=sum(t["survival_pressure"] for t in d),
        pressure_success=sum(t["pressure_pass"] for t in d),
        first_hit_median=pct([t["first_hit"] for t in valid if t["first_hit"]], 50),
        switch_hit_median=pct([t["hit_delay"] for t in won if t["forced"] and t["hit_delay"]], 50),
        lower_first=sum(t.get("unequal", False) and t.get("low_chosen", False) for t in valid),
        low_opportunity=sum(t.get("unequal", False) for t in valid),
        simultaneous_kill=sum(t["route"] == "same_tick" for t in won),
        confirmed_room=sum(t["room_confirmed"] is True for t in d),
        possible=sum(t["opportunities"] for t in valid),
        first_far=sum(t["far_first"] for t in valid),
        key_effects=sum(t["opening_effect"] for t in valid),
        active_episodes=sum(t["active_episode"] for t in valid),
        key_changed_episodes=sum(t["action_effect_episode"] for t in valid),
        decisions=sum(t["decisions"] for t in valid),
    )
    for k, den in (
        ("kill", n),
        ("clean", n),
        ("win_valid", nv),
        ("clean_valid", nv),
        ("miss", v["casts"]),
        ("multi", v["casts"]),
        ("active", v["opportunities"]),
        ("unchanged", v["active"]),
        ("changed", v["active"]),
        ("first_far", nv),
        ("loss", nv),
        ("hurt", nv),
        ("danger_pass", v["latest_danger"]),
        ("pressure_success", v["pressure_all"]),
    ):
        v[k + "_rate"] = v[k] / den if den else None
    return v


def group_pairs(trials, cohort, d, peer):
    match = lambda q: (q["name"], q["rep"])
    sel = [r for r in trials if r["arm"] == "active"]
    opp = {match(r): r for r in trials if r["arm"] == peer}
    assert len(opp) == len(sel)
    result = []
    for x in sel:
        y = opp[match(x)]
        ok = not x["technical"] and not y["technical"]
        result.append(
            dict(
                domain=d,
                cohort=cohort,
                peer=peer,
                valid=ok,
                name=x["name"],
                rep=x["rep"],
                group=x["group"],
                focal_id=x["id"],
                other_id=y["id"],
                same_initial_slot=x["slot"] == y["slot"],
                same_initial_role=x["far_first"] == y["far_first"],
                **{
                    label + "_" + k: t[k]
                    for t, label in ((x, "active"), (y, "other"))
                    for k in (
                        "kill",
                        "clean",
                        "loss",
                        "frames",
                        "miss",
                        "casts",
                        "dash_requests",
                        "multi",
                        "active",
                        "changed",
                        "forced",
                        "post_loss",
                        "p95",
                    )
                    if k in t
                },
            )
        )
    table = []
    for metric in (
        "clean",
        "valid_clean",
        "valid_kill",
        "loss",
        "frames",
        "miss",
        "multi",
        "dash_requests",
        "safety_first",
    ):
        vals = []
        for pair in result:
            if metric != "clean" and not pair["valid"]:
                continue
            if metric == "frames" and not (pair["active_kill"] and pair["other_kill"]):
                continue
            if metric == "safety_first":

                def key(name, p=pair):
                    return (
                        p[name + "_kill"],
                        p[name + "_clean"],
                        -p[name + "_loss"],
                        -p[name + "_frames"],
                        -p[name + "_miss"],
                    )

                diff = int(key("active") > key("other")) - int(key("active") < key("other"))
            else:
                k = metric.removeprefix("valid_")
                diff = (pair["active_" + k] - pair["other_" + k]) * (
                    1 if k in ("kill", "clean", "multi") else -1
                )
            vals.append((pair["name"], diff))
        for unit in ("pairs", "openings"):
            score = (
                [v for n, v in vals]
                if unit == "pairs"
                else [sum(v for n, v in vals if n == z) for z in sorted({n for n, v in vals})]
            )
            win = sum(t > 0 for t in score)
            lose = sum(t < 0 for t in score)
            n = win + lose
            # Descriptive paired sign test excludes ties, only on program clusters.
            p = (
                min(1.0, 2 * sum(math.comb(n, i) for i in range(min(win, lose) + 1)) / 2**n)
                if n and unit == "openings"
                else None
            )
            table.append(
                dict(
                    domain=d,
                    cohort=cohort,
                    peer=peer,
                    metric=metric,
                    unit=unit,
                    n=len(score),
                    wins=win,
                    ties=len(score) - n,
                    losses=lose,
                    total_advantage=sum(score),
                    two_sided_sign=p,
                )
            )
    return result, table


def compile_tables(packages, folder):
    data = []
    allstats = {}
    matrix = []
    individual = []
    scores = []
    pairs = []
    groups = []
    for stage, (trials, raw, sim) in packages.items():
        for d, qs in (("live", trials), ("sim", sim)):
            built = [record(t, raw[t["id"]] if d == "live" else t, d, stage) for t in qs]
            data += built
            for cohort in sorted({t["cohort"] for t in built}):
                arr = [r for r in built if r["cohort"] == cohort]
                arms = sorted({q["arm"] for q in arr})
                for arm in arms:
                    sub = [t for t in arr if t["arm"] == arm]
                    a = stats(sub)
                    allstats[d + "/" + cohort + "/" + arm] = a
                    tags = dict(domain=d, cohort=cohort, arm=arm)
                    matrix.append(tags | a)
                    for name in sorted({t["name"] for t in sub}):
                        individual.append(
                            tags | dict(name=name) | stats([r for r in sub if r["name"] == name])
                        )
                    for group in sorted({r["group"] for r in sub}):
                        groups.append(
                            tags
                            | dict(group=group)
                            | stats([r for r in sub if r["group"] == group])
                        )
                    if "active" in arms and arm not in ("idle", "active"):
                        details, table = group_pairs(arr, cohort, d, arm)
                        scores += table
                        pairs += details
    delta = []
    for name, r in allstats.items():
        if not name.startswith("live/"):
            continue
        _, cohort, arm = name.split("/")
        s = allstats["sim/" + cohort + "/" + arm]
        for k, den in (
            ("clean_rate", "n"),
            ("kill_rate", "n"),
            ("clean_valid_rate", "valid"),
            ("loss_rate", "valid"),
            ("active_rate", "opportunities"),
            ("miss_rate", "casts"),
            ("multi_rate", "casts"),
            ("worst", "valid"),
            ("p95", "kill"),
            ("mean", "kill"),
            ("median", "kill"),
            ("unchanged_rate", "active"),
            ("post_loss", "valid"),
        ):
            delta.append(
                dict(
                    cohort=cohort,
                    arm=arm,
                    metric=k,
                    live=r[k],
                    live_n=r[den],
                    sim=s[k],
                    sim_n=s[den],
                    live_minus_sim=r[k] - s[k] if None not in (r[k], s[k]) else None,
                )
            )
    csvout(folder / "episodes.csv", data)
    csvout(folder / "conditions.csv", individual)
    csvout(folder / "groups.csv", groups)
    csvout(folder / "metrics.csv", matrix)
    csvout(folder / "gaps.csv", delta)
    csvout(folder / "matched.csv", pairs)
    csvout(folder / "comparisons.csv", scores)
    write(folder / "summary.json", allstats)
    write(folder / "failures.json", [r for r in data if r["arm"] != "idle" and not r["clean"]])
    return data, allstats


def controls(folder, data):
    details = []
    risk = []
    for d in ("live", "sim"):
        rows = [r for r in data if r["domain"] == d]
        for cohort in ("pressure", "blind", "handover"):
            group = [r for r in rows if r["cohort"] == cohort and r["arm"] != "idle"]
            mapping = {
                (r["name"], r["rep"]): r
                for r in rows
                if r["arm"] == "idle" and r["cohort"] == ("idle" if cohort == "blind" else cohort)
            }
            for t in group:
                other = mapping[t["name"], t["rep"]]
                risk.append(
                    dict(
                        domain=d,
                        cohort=cohort,
                        name=t["name"],
                        rep=t["rep"],
                        policy=t["arm"],
                        trial=t["id"],
                        idle_trial=other["id"],
                        idle_hurt=other["loss"] > 0,
                        first_idle_hurt=other["first_hurt"],
                        valid=not t["technical"] and not other["technical"],
                        kill=t["kill"],
                        clean=t["clean"],
                        loss=t["loss"],
                        swaps=t["active"],
                        frames=t["frames"],
                    )
                )
        for q in (r for r in rows if r["cohort"] == "lead"):
            t = next(
                r
                for r in rows
                if r["cohort"] == "blind" and all(q[k] == r[k] for k in ("name", "rep", "arm"))
            )
            details.append(
                dict(
                    domain=d,
                    arm=q["arm"],
                    name=q["name"],
                    rep=q["rep"],
                    **{
                        prefix + "_" + k: r[k]
                        for prefix, r in (("regular", t), ("earlier", q))
                        for k in (
                            "id",
                            "loss",
                            "early_loss",
                            "kill",
                            "clean",
                            "frames",
                            "aligned_end",
                            "technical",
                            "limit",
                        )
                    },
                )
            )
    csvout(folder / "lead.csv", details)
    csvout(folder / "idle-pairs.csv", risk)


def trainer_report(folder):
    selection = read(OUT / "selection.json")
    train = []
    runs = []
    idx = []
    imitation = []
    for group in ("train", "smoke"):
        for path in sorted((OUT / group).iterdir()):
            if not path.is_dir():
                continue
            meta = read(path / "summary.json")
            rec = dict(
                experiment=group,
                run=path.name,
                **{k: v for k, v in meta.items() if k != "validation"},
                **meta["validation"],
            )
            runs.append(rec)
            if meta["mode"] != "opening":
                settings = read(path / "settings.json")
                check = 0
                train.append(
                    dict(
                        run=path.name,
                        stage=group,
                        step=0,
                        **{("val_" + k): v for k, v in settings["initial_validation"].items()},
                    )
                )
                for l in (path / "ppo.jsonl").read_text().splitlines():
                    t = __import__("json").loads(l)
                    if "validation" in t:
                        check += 1
                    train.append(
                        dict(
                            run=path.name,
                            stage=group,
                            **{k: v for k, v in t.items() if k != "validation"},
                            **{("val_" + k): v for k, v in t.get("validation", {}).items()},
                        )
                    )
            else:
                check = 0
                bc = read(path / "imitation.json")
                for mode in ("opening", "full"):
                    for j, (loss, agreement) in enumerate(bc[mode], 1):
                        imitation.append(
                            dict(
                                experiment=group,
                                seed=meta["seed"],
                                stage=mode,
                                step=j,
                                loss=loss,
                                agreement=agreement,
                            )
                        )
            files = sorted(path.glob("step-*.pt"))
            assert len(files) == check + 1
            for f in files:
                step = int(f.stem.split("-")[1])
                idx.append(
                    dict(
                        run=path.name,
                        experiment=group,
                        step=step,
                        best=step == meta["best"],
                        deployed=step == meta["best"]
                        and group == "train"
                        and path.name in [q["name"] for q in selection["selected"].values()],
                        file=f.relative_to(OUT).as_posix(),
                        sha256=sha(f),
                    )
                )
    csvout(folder / "training.csv", train)
    csvout(folder / "validation.csv", runs)
    csvout(folder / "imitation.csv", imitation)
    csvout(folder / "checkpoints.csv", idx)
