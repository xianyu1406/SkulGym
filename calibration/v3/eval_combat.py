"""Fixed-window event matching, full autonomous and exogenous-target evaluations."""

import csv
import gzip
from collections import Counter, defaultdict
from dataclasses import replace

import numpy as np
import torch
from data import CFG, MOVE, actors, events, motion, stats, write
from keys import wire

from skulgym import Rules, SkulGym
from skulgym import layout as L
from skulgym.combat import hold
from skulgym.replay import Recorder


# Derive typed event series. An attack with no health callback remains a whiff.
def actual(t):
    series = defaultdict(list)
    health = []
    ids = t.states[0]["enemyIds"][:2]
    for j, s in enumerate(t.states[1:], 1):
        for e in events(s):
            kind = e["kind"]
            if e["src"] == t.player:
                k = motion(e)
                if kind == "start":
                    series["start"].append((j, k))
                    if k in ("AttackA", "AttackB", "JumpAttack", "Skill", "Skill_Reborn"):
                        series["attack"].append((j, k))
                if kind == "cast":
                    series["cast"].append((j, k))
                if kind == "fire":
                    series["fire"].append((j, "head"))
                if kind == "end" and k in (
                    "AttackA",
                    "AttackB",
                    "JumpAttack",
                    "Skill",
                    "Skill_Reborn",
                ):
                    series["end"].append((j, k))
                if kind == "health":
                    role = ids.index(e["dst"]) if e["dst"] in ids else 2
                    series["touch"].append((j, role))
                    if e["amount"] > 0:
                        series["hit"].append((j, role))
            if e["dst"] == t.player and kind == "health":
                key = e["key"]
                series["contact"].append((j, key))
                if e["amount"] > 0:
                    series["hurt"].append((j, key))
                elif s["hasEvasion"] and s["evasion"]:
                    series["evade"].append((j, key))
                elif s["hasInvulnerability"] and s["invulnerability"]:
                    series["immune"].append((j, key))
                else:
                    series["unclassified"].append((j, key))
                health.append(
                    [j, e["src"], key, e["shot"], s["evasion"], s["invulnerability"], e["amount"]]
                )
    return series, health


def match(real, pred):
    left = list(range(len(pred)))
    pairs = []
    miss = []
    for j, key in real:
        options = [k for k in left if pred[k][1] == key and abs(pred[k][0] - j) <= 2]
        if not options:
            miss.append((j, key))
            continue
        k = min(options, key=lambda ix: abs(pred[ix][0] - j))
        pairs.append([j, pred[k][0], key])
        left.remove(k)
    return dict(
        tp=len(pairs),
        fn=len(miss),
        fp=len(left),
        n=len(real),
        predicted=len(pred),
        matched=pairs,
        missing=miss,
        extra=[pred[k] for k in left],
    )


def target_inputs(t, c, size):
    # Only target geometry is an external input. Keep identity fixed at reset.
    # Sample the previous gate (before the next action), never controller state or HP.
    table = np.zeros((size, 8), dtype=np.int32)
    slots = t.states[0]["enemyIds"][:2]
    x0, y0 = t.states[0]["x"], t.states[0]["y"]
    for j, s in enumerate(t.states[:-1]):
        table[j, [0, 4]] = -50000
        for actor in actors(s):
            if actor["id"] not in slots:
                continue
            k = slots.index(actor["id"]) * 4
            left, b, r, u = actor["box"]
            table[j, k : k + 4] = np.rint(
                [
                    c.spawn_x + 1000 * ((left + r) / 2 - x0),
                    1000 * (b - y0),
                    500 * (r - left),
                    1000 * (u - b),
                ]
            )
    return table


def batch(trials, profile, device, backend="warp", repeat=1, record=None):
    c = replace(Rules.load(CFG / (profile + ".json")), repeat=repeat)
    env = SkulGym(len(trials), device, config=c, backend=backend, reuse_buffers=True, seed=431)
    length = max(len(t.actions) for t in trials)
    bank = torch.tensor(
        [t.actions + [0] * (length - len(t.actions)) for t in trials], device=device
    ).T.contiguous()
    exogenous = profile == "targets"
    if exogenous:
        track = torch.from_numpy(np.stack([target_inputs(t, c, length) for t in trials], 1)).to(
            device
        )
        columns = [L.BX, L.BY, L.W1, L.H1, L.X2, L.Y2, L.W2, L.H2]
        indices = torch.tensor(columns, device=device)
    if profile == "archer":
        # Only the initial state defines which patrol phase and speed we see.
        # No fire times, subsequent positions, or contacts are supplied.
        first = [t.states[0] for t in trials]
        idx = [s["enemyNames"].index("CarleonArcher") * 13 for s in first]
        env.state[:, L.BX] = torch.tensor(
            [c.spawn_x + round(s["enemies"][k] * 1000) for s, k in zip(first, idx, strict=True)],
            device=device,
        )
        env.state[:, L.TGT_VX] = torch.tensor(
            [round(s["enemies"][k + 2] * 1e6 / c.hz) for s, k in zip(first, idx, strict=True)],
            device=device,
        )
        env.load_state(env.save_state())
    cache = [env.state.clone()]
    labels = []
    masks = [env.action_mask.clone()]
    outputs = []
    rec = Recorder(env) if record is not None else None
    for j in range(0, length, repeat):
        if exogenous:
            env.state.index_copy_(1, indices, track[j])
        _obs, reward, t, u, info = rec.step(bank[j]) if rec else env.step(bank[j])
        cache.append(env.state.clone())
        labels.append(info["events"].clone())
        masks.append(info["action_mask"].clone())
        outputs.append(
            torch.stack(
                [
                    reward,
                    t,
                    u,
                    info["dealt"],
                    info["taken"],
                    info["physics_steps"],
                    info["rejected"],
                ],
                dim=1,
            )
        )
    if rec is not None:
        rec.tape().save(record)
    return [torch.stack(t).cpu().numpy() for t in (cache, labels, masks, outputs)]


def simulate_events(st, log):
    d = defaultdict(list)
    for j, (start, cast, hits, fire, hurt, evade, _crit, _buffer, end, attempt) in enumerate(
        log.tolist(), 1
    ):
        if start:
            d["start"].append((j, MOVE[start]))
            if start <= 5:
                d["attack"].append((j, MOVE[start]))
        if end > 0:
            d["end"].append((j, MOVE[end]))
        if end < 0:
            d["interrupted"].append((j, MOVE[-end]))
        if cast:
            d["cast"].append((j, MOVE[cast]))
        if fire:
            d["fire"].append((j, "head"))
        for k in range(2):
            bit = 1 << k
            if hits & bit:
                d["hit"].append((j, k))
                d["touch"].append((j, k))
            source = "Melee" if k == 0 else "Projectile"
            if attempt & bit:
                d["contact"].append((j, source))
            if hurt & bit:
                d["hurt"].append((j, source))
            if evade & bit:
                d["evade"].append((j, source))
    return d


def compare(t, profile, st, log, flags, output, stream):
    n = len(t.actions)
    st = st[: n + 1]
    log = log[:n]
    output = output[:n]
    real, health = actual(t)
    sim = simulate_events(st, log)
    scores = {
        key: match(real[key], sim[key])
        for key in (
            "start",
            "attack",
            "cast",
            "end",
            "fire",
            "touch",
            "hit",
            "contact",
            "hurt",
            "evade",
        )
    }
    # Event-free trials count in the separate binary hit/miss matrix.
    binary = {
        key: [int(bool(real[key])), int(bool(sim[key]))] for key in ("hit", "hurt", "evade", "fire")
    }
    a = np.array(
        [
            [
                r["x"],
                r["y"],
                r["facing"],
                r["grounded"],
                r["hp"],
                r["damage"],
                r["skill1Cd"],
                r["skill2Cd"],
            ]
            for r in t.states
        ]
    )
    a[:, :2] -= a[:1, :2].copy()
    b = st[:, [L.X, L.Y, L.FACE, L.GROUND, L.HP]].astype(float)
    b[:, :2] = (b[:, :2] - b[:1, :2].copy()) * 0.001
    dealt = np.r_[0, np.cumsum(output[:, 3])]
    b = np.column_stack([b, dealt, st[:, L.SCD] / 360, st[:, L.CD2] / 180])
    err = abs(a - b)
    result = {
        "file": t.key,
        "split": t.split,
        "group": t.group,
        "profile": profile,
        "rep": t.meta["rep"],
        "n": n,
        "score": scores,
        "binary": binary,
        "incoming": health,
        "ignored": {k: real[k] for k in ("immune", "unclassified")},
        "live_damage": a[-1, 5],
        "sim_damage": b[-1, 5],
        "live_hp": a[-1, 4],
        "sim_hp": b[-1, 4],
        "damage_error": err[-1, 5],
        "hp_error": err[-1, 4],
        "max_x": err[:, 0].max(),
        "max_y": err[:, 1].max(),
        "cd1_ticks": err[:, 6].max() * 360,
        "cd2_ticks": err[:, 7].max() * 180,
    }
    # All action arrivals, including buffered attempts and no-responses.
    presses = [i for i, s in enumerate(t.states) if i and s["pressed"] & 496]
    result["mask"] = dict(tp=0, fn=0, fp=0, tn=0, n=0)
    result["presses"] = []
    for i in presses:
        code = t.actions[i - 1]
        allow = bool(flags[i - 1, code])
        need = wire(code) >> 4
        resp = []
        for j, key in real["start"]:
            bkey = {
                "Jump": 1,
                "Dash": 2,
                "AttackA": 4,
                "AttackB": 4,
                "JumpAttack": 4,
                "Skill": 8,
                "Skill_Reborn": 16,
            }.get(key, 0)
            if (
                i <= j <= i + 16
                and need & bkey
                and not any(i < u <= j and (wire(t.actions[u - 1]) >> 4) & bkey for u in presses)
            ):
                resp.append(j)
        result["mask"]["n"] += 1
        result["mask"]["tp" if allow and resp else "fp" if allow else "fn" if resp else "tn"] += 1
        result["presses"].append([i, code, allow, resp[0] if resp else None])
    result["direction_errors"] = sum(
        int(a[i, 2] != b[i, 2]) for i, _, _ in real_start_pairs(scores)
    )
    result["timing"] = {}
    for name, key in (("onset", "attack"), ("cast", "cast"), ("hit", "hit"), ("hurt", "hurt")):
        result["timing"][name] = [abs(j - k) for j, k, _ in scores[key]["matched"]]
    result["timing"]["first_hit"] = (
        [abs(real["hit"][0][0] - sim["hit"][0][0])] if real["hit"] and sim["hit"] else []
    )
    # Return to idle is only measured on uncancelled, observed clip ends.
    result["timing"]["recovery"] = [
        abs(j - k) for j, k, _ in scores["end"]["matched"] if not t.states[j]["actionType"]
    ]
    result["timing"]["first_recovery"] = []
    ended = [i for i, _ in real["end"] if not t.states[i]["actionType"]]
    ended_sim = [i for i, _ in sim["end"] if not st[i, L.MODE]]
    if ended and ended_sim:
        result["timing"]["first_recovery"] = [abs(ended[0] - ended_sim[0])]
    land = [np.flatnonzero(np.diff(r[:, 3]) > 0) + 1 for r in (a, b)]
    result["land"] = [abs(float(a[i, 0] - b[j, 0])) for i, j in zip(*land, strict=False)]
    result["landing_frames"] = [abs(int(i - j)) for i, j in zip(*land, strict=False)]
    result["landing_counts"] = [len(x) for x in land]
    result["knockback"] = []
    for i, _ in real["hurt"]:
        if i + 10 <= n:
            result["knockback"].append(
                abs(float((a[i + 10, 0] - a[i, 0]) - (b[i + 10, 0] - b[i, 0])))
            )
    first = None
    result["labels"] = {"real": {k: v for k, v in real.items() if v}, "sim": dict(sim)}
    onset = {i: k for i, k in real["start"]}
    for j, row in enumerate(t.states):
        e = log[j - 1].tolist() if j else [0] * 10
        fields = [
            k
            for k, diff, eps in zip(
                ("x", "y", "face", "ground", "hp", "damage", "cd1", "cd2"),
                err[j],
                (0.002, 0.002, 0, 0, 0, 0, 0.002, 0.003),
                strict=True,
            )
            if diff > eps
        ]
        if onset.get(j, "idle") != MOVE.get(e[0], "idle"):
            fields.append("start")
        if fields and not first:
            first = dict(tick=j, fields=fields, real=a[j].tolist(), sim=b[j].tolist())
        stream.writerow(
            [
                profile,
                t.key,
                t.split,
                t.group,
                j,
                row["frame"],
                row["unityFrame"],
                row["dt"],
                row["actorDt"],
                t.actions[j - 1] if j else 0,
                row["pressed"],
                row["held"],
                row["released"],
                row["actionType"],
                row["motionClip"],
                *a[j],
                *b[j],
                *e,
                int(st[j, L.MODE]),
                int(st[j, L.AGE]),
                int(st[j, L.SERIAL]),
                int(st[j, L.HEAD]),
                int(st[j, L.SAFE]),
                int(row["evasion"]),
                int(row["invulnerability"]),
                int(row["blocked"]),
                int(row["room"]),
            ]
        )
    result["first"] = first
    return result


def real_start_pairs(scores):
    return scores["start"]["matched"]


def reduce(rows):
    result = {"n": len(rows), "first": sum(r["first"] is not None for r in rows)}
    if not rows:
        return result
    counts = {}
    for name in rows[0]["score"]:
        counts[name] = {
            k: sum(r["score"][name][k] for r in rows) for k in ("tp", "fn", "fp", "n", "predicted")
        }
    counts["mask"] = {k: sum(r["mask"][k] for r in rows) for k in ("n", "tp", "fn", "fp", "tn")}
    result["events"] = counts
    result["presses"] = sum(len(r["presses"]) for r in rows)
    result["no_response"] = sum(not x[3] for r in rows for x in r["presses"])
    result["binary"] = {}
    for k in rows[0]["binary"]:
        mat = Counter({(1, 1): 0, (0, 0): 0, (0, 1): 0, (1, 0): 0})
        mat.update(tuple(r["binary"][k]) for r in rows)
        result["binary"][k] = {
            "tp": mat[1, 1],
            "tn": mat[0, 0],
            "fn": mat[1, 0],
            "fp": mat[0, 1],
            "n": len(rows),
        }
    result["timing"] = {
        k: stats([v for r in rows for v in r["timing"][k]]) for k in rows[0]["timing"]
    }
    result["errors"] = {
        k: stats([r[k] for r in rows])
        for k in ("max_x", "max_y", "hp_error", "damage_error", "cd1_ticks", "cd2_ticks")
    }
    for k in ("land", "landing_frames", "knockback"):
        result["errors"][k] = stats([x for r in rows for x in r[k]])
    result["landing_missed"] = sum(
        max(0, r["landing_counts"][0] - r["landing_counts"][1]) for r in rows
    )
    result["landing_extra"] = sum(
        max(0, r["landing_counts"][1] - r["landing_counts"][0]) for r in rows
    )
    return result


def run(trials, out, device):
    grouped = defaultdict(list)
    for t in trials:
        if t.scene == "entry":
            grouped["entry"].append(t)
        elif t.states[0]["map"] == "05(Clone)":
            grouped["ent"].append(t)
            if t.group in ("ground", "air", "chain", "skill", "crit"):
                grouped["targets"].append(t)
        elif t.states[0]["map"] == "29(Clone)":
            grouped["archer"].append(t)
        else:
            raise ValueError("unmodelled scene " + t.key)
    rows = []
    proof = {}
    columns = ["x", "y", "face", "ground", "hp", "damage", "cd1", "cd2"]
    with gzip.open(out / "frames.csv.gz", "wt", encoding="utf8", newline="") as f:
        stream = csv.writer(f)
        stream.writerow(
            [
                "profile",
                "file",
                "split",
                "group",
                "tick",
                "game",
                "unity",
                "dt",
                "actorDt",
                "key",
                "pressed",
                "held",
                "released",
                "action",
                "clip",
                *columns,
                *["sim_" + k for k in columns],
                "start",
                "cast",
                "targets",
                "fire",
                "hurt",
                "evaded",
                "critical",
                "buffered",
                "end",
                "attempt",
                "mode",
                "age",
                "instance",
                "head",
                "safe",
                "evasion",
                "invulnerable",
                "input_lock",
                "room",
            ]
        )
        for profile, ts in grouped.items():
            print("simulate", profile, len(ts), flush=True)
            st, log, flags, reward = batch(
                ts,
                profile,
                device,
                record=out / (profile + ".npz") if profile != "targets" else None,
            )
            check = None
            if device == "cuda":
                check = [
                    np.array_equal(x, y)
                    for x, y in zip(
                        (st, log, flags, reward), batch(ts, profile, "cpu", "rust"), strict=True
                    )
                ]
                assert all(check)
            proof[profile] = dict(n=len(ts), cuda_rust=check, rows=[t.key for t in ts])
            for k, t in enumerate(ts):
                rows.append(
                    compare(t, profile, st[:, k], log[:, k], flags[:, k], reward[:, k], stream)
                )
            if profile != "targets":
                eligible = []
                for k, t in enumerate(ts):
                    keys = t.actions
                    if all(v == hold(keys[j - j % 4]) for j, v in enumerate(keys) if j % 4):
                        eligible.append(k)
                coarse = batch(ts, profile, device, repeat=4)[0]
                good = all(
                    np.array_equal(
                        coarse[: len(ts[k].actions) // 4 + 1, k],
                        st[: len(ts[k].actions) + 1 : 4, k],
                    )
                    for k in eligible
                )
                proof[profile].update(repeat4_count=len(eligible), repeat4_equal=good)
                assert good
    summary = {}
    for split in ("fit", "holdout", "blind"):
        group = [r for r in rows if r["split"] == split]
        summary[split] = {"autonomous": reduce([r for r in group if r["profile"] != "targets"])}
        for key in ("profile", "group"):
            for name in sorted({r[key] for r in group}):
                summary[split][key + "_" + name] = reduce(
                    [
                        r
                        for r in group
                        if r[key] == name and (key == "profile" or r["profile"] != "targets")
                    ]
                )
    write(out / "events.json", rows)
    write(out / "scores.json", summary)
    write(out / "differential.json", proof)
    return rows, summary
