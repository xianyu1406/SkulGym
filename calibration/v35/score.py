"""Independent first-pass verification and closed-loop vs forced-input diagnostics."""

import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

import numpy as np
import torch
from evaluate import schedule, simulate
from plan import HELD
from seal import CFG, DATA, WEIGHTS, read, sha, verify, write

from skulgym.first_hit.interface import (
    OUTCOMES,
    Binding,
    LiveWindow,
    controller,
    expand,
    judge,
)


def decode(p):
    with gzip.open(p, "rt", encoding="utf8") as f:
        return [json.loads(x) for x in f]


def csv_file(p, rows):
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def live_episode(item, record, settings, weights, parity):
    path = DATA / "live" / record["file"]
    assert sha(path) == record["sha256"]
    rows = decode(path)
    assert rows[0]["trial"] == item
    case = HELD[item["case"]]
    assert rows[0]["preparation"] == case
    assert [r["code"] for r in rows if r["kind"] == "prepare"] == case["keys"]
    spawn = rows[1]["state"]
    origin = next(r["state"] for r in reversed(rows) if r["kind"] == "prepare")
    binding = Binding.bind(origin, "first")
    assert record["target"] == binding.ids[0]
    assert Binding.bind(spawn, "ent").ids[record["slot"]] == record["target"]
    assert not origin["taken"] and not origin["damage"] and origin["grounded"]
    rng = np.random.default_rng(item["rng_seed"])
    w = LiveWindow(origin, binding)
    first = w.obs()
    hist = []
    ticks = []
    status = 0
    sub = 0
    for row in rows:
        kind = row["kind"]
        if kind == "decision":
            assert not status and sub == 0
            obs = w.obs()
            assert np.allclose(obs, row["obs"], atol=1e-7)
            key, score = controller(item["policy"], obs, len(hist), rng, settings, weights)
            assert key == row["code"] and np.allclose(score, row["scores"], atol=2e-5)
            if item["policy"] == "ppo":
                parity.append((obs, score))
            hist.append(row)
        elif kind == "tick":
            assert not status
            s = row["state"]
            code = expand(key)[sub]
            assert row["code"] == code and s["held"] == row["requested"] == (
                code % 3 + (64 if code >= 9 else 0)
            )
            expected = s["held"] & ~w.state["held"]
            released = w.state["held"] & ~s["held"]
            assert s["pressed"] == expected and s["released"] == released
            assert s["frame"] == w.state["frame"] + 1 and s["bindFrame"] + 1 == s["unityFrame"]
            assert s["playerId"] == record["player"]
            assert not s["items"] and not any(s["traits"]) and s["skull"] == "Skul"
            status, event = judge(w.state, s, binding)
            if not status and len(ticks) + 1 == 96:
                status = 5
            assert event == row["event"] and status == row["status"]
            active = [
                e for e in s["events"] if e["src"] == record["player"] and e["tag"] == "BasicAttack"
            ]
            onset = any(e["kind"] == "start" for e in active)
            cast = any(e["kind"] == "cast" for e in active)
            target = binding.get(s)
            ticks.append(
                dict(
                    age=row["frame"],
                    code=code,
                    x=s["x"],
                    y=s["y"] - origin["y"],
                    facing=s["facing"],
                    ground=s["grounded"],
                    hp=s["hp"],
                    dx=target[1] if target else None,
                    dy=target[2] if target else None,
                    target_hp=target[3] if target else 0,
                    onset=onset,
                    cast=cast,
                    status=status,
                    **event,
                )
            )
            w.advance(s)
            sub += 1
            if sub == 4 or status:
                w.finish(key)
                sub = 0
    assert OUTCOMES[status] == record["status"] == rows[-1]["status"]
    assert np.allclose(w.obs(), rows[-1]["obs"], atol=1e-7)
    return dict(
        history=hist,
        ticks=ticks,
        status=record["status"],
        slot=record["slot"],
        dx=float(first[0] * 4),
        age=len(ticks),
    )


def first(seq, field):
    return next((r["age"] for r in seq if r[field]), None)


def tick_sim(r):
    return dict(
        age=r["age"],
        code=r["code"],
        x=r["x"] / 1000 - 5,
        y=r["y"] / 1000,
        facing=r["facing"],
        ground=bool(r["ground"]),
        hp=r["hp"],
        dx=r["target_dx"] / 1000,
        dy=r["target_dy"] / 1000,
        target_hp=r["target_hp"],
        target_hit=bool(r["target_loss"]),
        other_hit=bool(r["other_loss"]),
        hurt=bool(r["taken"]),
        onset=r["onset"] in (1, 2),
        cast=r["cast"] in (1, 2),
        status=r["status"],
    )


def compact(source, item, data):
    real = source == "live"
    ticks = data["ticks"] if real else list(map(tick_sim, data["ticks"]))
    hist = data["history"]
    presses = [4 * j + 1 for j, r in enumerate(hist) if r["code"] >= 9]
    whiffs = [r for r in ticks if r["cast"] and not r["target_hit"] and not r["other_hit"]]
    return item | dict(
        source=source,
        dx=data["dx"] if real else hist[0]["obs"][0] * 4,
        slot=data["slot"] if real else data["ticks"][0]["target_slot"],
        status=data["status"],
        success=int(data["status"] == "success"),
        frames=len(ticks),
        first_press=presses[0] if presses else None,
        first_attack=first(ticks, "onset"),
        first_hit=first(ticks, "target_hit"),
        first_hurt=first(ticks, "hurt"),
        whiffs=len(whiffs),
        casts=sum(bool(r["cast"]) for r in ticks),
        presses=len(presses),
        attack_starts=sum(bool(r["onset"]) for r in ticks),
    )


def aggregate(rows):
    def med(field):
        seq = [r[field] for r in rows if r.get(field) is not None]
        return median(seq) if seq else None

    n = len(rows)
    wins = sum(r["success"] for r in rows)
    casts = sum(r["casts"] for r in rows)
    counts = Counter(r["status"] for r in rows)
    return dict(
        n=n,
        success=wins,
        rate=wins / n,
        median_first_press=med("first_press"),
        median_first_attack=med("first_attack"),
        median_first_hit=med("first_hit"),
        median_end=med("frames"),
        whiff_episodes=sum(r["whiffs"] > 0 for r in rows),
        whiff_rate=sum(r["whiffs"] > 0 for r in rows) / n,
        casts=casts,
        whiff_casts=sum(r["whiffs"] for r in rows),
        presses=sum(r["presses"] for r in rows),
        starts=sum(r["attack_starts"] for r in rows),
        hurt_rate=counts["hurt_first"] / n,
        **{k: counts[k] for k in OUTCOMES[2:]},
    )


def compare_one(t, s, forced):
    q = {
        "initial_slot_equal": t["slot"] == s["ticks"][0]["target_slot"],
        "first_input": None,
        "first_action": None,
        "first_position": None,
        "first_target": None,
        "first_event": None,
        "first_outcome": None,
        "frames": [],
    }
    for j, (live, sim) in enumerate(zip(t["history"], s["history"], strict=False)):
        a = np.array(live["obs"])
        b = np.array(sim["obs"])
        if q["first_input"] is None and np.max(np.abs(a - b)) > 0.002:
            q["first_input"] = {"age": 4 * j, "fields": np.flatnonzero(abs(a - b) > 0.002).tolist()}
        if q["first_action"] is None and live["code"] != sim["code"]:
            q["first_action"] = j * 4 + 1
    for real, approx in zip(t["ticks"], forced["ticks"], strict=False):
        m = tick_sim(approx)
        i = real["age"]
        assert m["code"] == real["code"]
        if q["first_position"] is None and (
            abs(real["x"] - m["x"]) > 0.002
            or abs(real["y"] - m["y"]) > 0.002
            or real["facing"] != m["facing"]
        ):
            q["first_position"] = i
        if q["first_target"] is None and (
            real["dx"] is None
            or abs(real["dx"] - m["dx"]) > 0.002
            or abs(real["dy"] - m["dy"]) > 0.002
        ):
            q["first_target"] = i
        if q["first_event"] is None and any(
            real[k] != m[k] for k in ("onset", "cast", "target_hit", "other_hit", "hurt")
        ):
            q["first_event"] = i
        if q["first_outcome"] is None and real["status"] != m["status"]:
            q["first_outcome"] = i
        q["frames"].append(
            [
                i,
                real["code"],
                real["dx"],
                m["dx"],
                real["x"],
                m["x"],
                int(real["onset"]),
                int(m["onset"]),
                int(real["cast"]),
                int(m["cast"]),
                real["status"],
                m["status"],
                real["target_hp"],
                m["target_hp"],
                real["hp"],
                m["hp"],
            ]
        )
    q["forced_end"] = OUTCOMES[q["frames"][-1][11]]
    return q


def score(out, device="cpu"):
    meta = verify()
    suite = read(DATA / "evaluation.json")
    protocol = read(CFG / "protocol.json")
    session = read(DATA / "live/session.json")
    for k in ("game_exited", "matched", "removed", "save_unchanged", "isolated"):
        assert session[k], k
    assert meta["actor"] == session["actor"] == session["actor_after"] == sha(WEIGHTS)
    assert session["freeze"] == sha(DATA / "freeze.json")
    assert session["started"] > meta["time"][:19]
    assert schedule() == suite["runs"]
    assert len(session["trials"]) == len(suite["runs"])
    with np.load(WEIGHTS, allow_pickle=False) as w:
        weights = dict(w)
    archived = read(DATA / "sim.json")
    reproduced, _ = simulate(suite["runs"], suite["params"], weights, device=device)
    assert all(
        x["ticks"] == y["ticks"] and x["status"] == y["status"]
        for x, y in zip(archived, reproduced, strict=True)
    )
    rows = []
    live = []
    parity = []
    for expected, trial, sim in zip(suite["runs"], session["trials"], archived, strict=True):
        assert all(trial[k] == v for k, v in expected.items())
        assert all(sim[k] == v for k, v in expected.items())
        result = live_episode(expected, trial, suite["params"], weights, parity)
        live.append(result)
        rows.extend([compact("sim", expected, sim), compact("live", expected, result)])
    commands = [[r["code"] for r in trial["history"]] for trial in live]
    forced, _ = simulate(suite["runs"], suite["params"], weights, device=device, forced=commands)
    comparisons = []
    index = []
    lines = [
        "age",
        "key",
        "live_dx",
        "sim_dx",
        "live_x",
        "sim_x",
        "live_start",
        "sim_start",
        "live_cast",
        "sim_cast",
        "live_outcome",
        "sim_outcome",
        "live_target_hp",
        "sim_target_hp",
        "live_player_hp",
        "sim_player_hp",
    ]
    for record, s, t, f in zip(session["trials"], archived, live, forced, strict=True):
        q = compare_one(t, s, f)
        path = "live/" + record["file"]
        index.append(
            dict(
                id=s["id"],
                policy=s["policy"],
                case=s["name"],
                source=path,
                sha256=record["sha256"],
                target_id=record["target"],
                slot=record["slot"],
                dx=t["dx"],
                facing=record["facing"],
                live=t["status"],
                sim=s["status"],
                **{k: v for k, v in q.items() if k != "frames"},
            )
        )
        comparisons.append(
            index[-1]
            | dict(frames=q["frames"], live_history=t["history"], sim_history=s["history"])
        )
    out.mkdir(exist_ok=True, parents=True)
    write(out / "comparison.json", dict(columns=lines, records=comparisons))
    write(
        out / "failures.json",
        [r for r in comparisons if r["live"] != "success" or r["live"] != r["sim"]],
    )
    csv_file(out / "episodes.csv", rows)
    csv_file(out / "index.csv", index)
    by = []
    overall = {}
    for source in ("sim", "live"):
        overall[source] = {}
        for name in protocol["baselines"]:
            choice = [r for r in rows if r["source"] == source and r["policy"] == name]
            overall[source][name] = aggregate(choice)
            for i, case in enumerate(HELD):
                items = [r for r in choice if r["case"] == i]
                assert len(items) == protocol["replicas"]
                by.append(
                    dict(
                        source=source,
                        policy=name,
                        name=case["name"],
                        case=i,
                        dx=min(r["dx"] for r in items),
                        dx_max=max(r["dx"] for r in items),
                        **aggregate(items),
                    )
                )
    csv_file(out / "groups.csv", by)
    checkpoint = torch.load(DATA / "training/agent.pt", map_location=device, weights_only=True)
    # Offline check uses separate torch operators, no optimizer or GPU requirement.
    inputs = np.array([x[0] for x in parity], np.float32)
    expected = np.array([x[1] for x in parity], np.float32)
    with torch.no_grad():
        x = torch.tensor(inputs, device=device)
        for i in (0, 2, 4):
            w = checkpoint["model"]
            x = torch.nn.functional.linear(x, w[f"pi.{i}.weight"], w[f"pi.{i}.bias"])
            if i < 4:
                x = torch.tanh(x)
        logits = x.cpu().numpy()
    assert np.allclose(logits, expected, atol=2e-5)
    summary = dict(
        results=overall,
        parity=dict(
            decisions=len(inputs),
            max_logit_abs=float(abs(logits - expected).max()),
            disagreements=int((logits.argmax(-1) != expected.argmax(-1)).sum()),
            device=device,
        ),
        binding_equal=sum(r["initial_slot_equal"] for r in index),
        action_divergences=sum(r["first_action"] is not None for r in index),
        sim_vs_live_differences=sum(r["sim"] != r["live"] for r in index),
        failures=sum(r["live"] != "success" for r in index),
        n=len(index),
        frozen=meta["time"],
        actor=meta["actor"],
        exit_checks={
            k: session[k] for k in ("matched", "save_unchanged", "removed", "game_exited")
        },
    )
    write(out / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=DATA / "results")
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    a = p.parse_args()
    score(a.out, a.device)
