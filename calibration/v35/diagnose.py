"""Post-transfer diagnostics only. Do not call during model selection."""

import argparse
from collections import Counter

import numpy as np
import torch
from plan import HELD
from score import csv_file, decode
from seal import DATA, WEIGHTS, read, sha, verify, write

from skulgym import layout as L
from skulgym.first_hit.interface import ACTIONS, OUTCOMES, Binding, numpy_policy
from skulgym.first_hit.task import FirstHit, prepare


def stress(weights, out):
    # Counterfactual on the same simulator states and weights; no influence on real scores.
    variants = (
        "observed",
        "zero_distance",
        "constant_3.5",
        "reverse_sign",
        "rotated_distance",
        "no_history",
    )
    cases = len(HELD)
    e = FirstHit(HELD, n=cases * len(variants), device="cpu", auto=False, trace=True)
    obs = e.reset(torch.arange(e.n) % cases)
    status = torch.zeros_like(e.age)
    first = torch.full_like(e.age, 97)
    for k in range(24):
        x = obs.numpy().reshape(len(variants), cases, -1).copy()
        x[1, :, :2] = 0
        x[2, :, :2] = 3.5 / 4
        x[3, :, 0] *= -1
        x[4, :, :2] = np.roll(x[4, :, :2], 1, axis=0)
        x[5, :, 8:] = 0.0
        a = torch.from_numpy(numpy_policy(weights, x.reshape(e.n, -1)).argmax(-1)).long()
        first = torch.where((status == 0) & (first == 97) & (a >= 3), 4 * k + 1, first)
        obs, _, _, _, info = e.step(a)
        status += info["status"]
    rows = []
    for j, name in enumerate(variants):
        for i, q in enumerate(HELD):
            k = j * cases + i
            rows.append(
                dict(
                    condition=name,
                    case=q["name"],
                    status=OUTCOMES[status[k].item()],
                    frames=e.age[k].item(),
                    first_press=first[k].item() if first[k] < 97 else None,
                )
            )
    csv_file(out / "ablation.csv", rows)
    return {
        name: dict(
            n=cases,
            success=sum(r["condition"] == name and r["status"] == "success" for r in rows),
            mean_length=float(np.mean([r["frames"] for r in rows if r["condition"] == name])),
        )
        for name in variants
    }


def start_check(out):
    p = DATA / "preparation"
    m = read(p / "session.json")
    assert all(m[k] for k in ("save_unchanged", "matched", "game_exited", "removed", "isolated"))
    cases = read(DATA.parent / "configs/v3.5/prepare.json")
    bank, slots = prepare(cases, "cpu")
    rows = []
    for i, (t, c) in enumerate(zip(m["trials"], cases, strict=True)):
        path = p / t["file"]
        assert sha(path) == t["sha256"]
        trace = decode(path)
        assert trace[0]["case"] == c
        s = trace[-1]["s"]
        initial = Binding.bind(trace[0]["s"], "ent")
        b = Binding.bind(s, "first")
        rank = initial.ids.index(b.ids[0])
        sim = bank[i]
        slot = slots[i].item()
        dist = (sim[L.BX if slot == 0 else L.X2] - sim[L.X]).item() / 1000
        rows.append(
            dict(
                group=t["name"],
                rep=t["rep"],
                slot_live=rank,
                slot_sim=slot,
                instance=b.ids[0],
                dx_live=b.get(s)[1],
                dx_sim=dist,
                dy=b.get(s)[2],
                error=abs(b.get(s)[1] - dist),
                facing=s["facing"],
                hp=s["hp"],
                taken=s["taken"],
                grounded=s["grounded"],
                frame=s["frame"],
                sha256=t["sha256"],
            )
        )
    csv_file(out / "preparation.csv", rows)
    return dict(
        n=len(rows),
        slot_match=sum(x["slot_live"] == x["slot_sim"] for x in rows),
        max_dx_error=max(x["error"] for x in rows),
        hp_unchanged=all(t["hp"] == 100 and not t["taken"] for t in rows),
    )


def run(out):
    verify()
    t = read(out / "comparison.json")
    failures = []
    checks = []
    responses = []
    decisions = []
    for r in t["records"]:
        raw = decode(DATA / r["source"])
        ticks = [q for q in raw if q["kind"] == "tick"]
        before = next(q["state"] for q in reversed(raw) if q["kind"] == "prepare")
        slot = r["target_id"]
        for q in ticks:
            s = q["state"]
            if q["event"]["target_hit"] or q["event"]["other_hit"]:
                for evt in s["events"]:
                    if (
                        evt["kind"] == "health"
                        and evt["src"] == s["playerId"]
                        and evt["amount"] > 0
                    ):
                        checks.append(
                            dict(
                                id=r["id"],
                                frame=q["frame"],
                                src=evt["src"],
                                target=slot,
                                recipient=evt["dst"],
                                intended=evt["dst"] == slot,
                                move=evt["move"],
                                kind=evt["key"],
                                clip=evt["clip"],
                                damage=evt["amount"],
                                remaining_hp=evt["hp"],
                                simultaneous_hurt=q["event"]["hurt"],
                            )
                        )
        if r["live"] != "success" or r["live"] != r["sim"]:
            if not r["initial_slot_equal"]:
                cause = "binding"
            elif r["first_action"] is not None:
                cause = "closed_loop_action"
            elif r["live"] == r["sim"]:
                cause = "same_outcome"
            elif r["first_target"] is not None and (
                r["first_position"] is None or r["first_target"] < r["first_position"]
            ):
                cause = "enemy_path"
            elif r["first_position"] is not None:
                cause = "player_motion"
            else:
                cause = "combat_or_timing"
            failures.append(
                dict(
                    id=r["id"],
                    policy=r["policy"],
                    case=r["case"],
                    live=r["live"],
                    sim=r["sim"],
                    source=r["source"],
                    first_target=r["first_target"],
                    first_position=r["first_position"],
                    first_event=r["first_event"],
                    first_outcome=r["first_outcome"],
                    forced_end=r["forced_end"],
                    category=cause,
                )
            )
        if r["policy"] == "ppo":
            for h in r["live_history"]:
                decisions.append(
                    dict(
                        id=r["id"],
                        case=r["case"],
                        decision=h["decision"],
                        input_dx=h["obs"][0] * 4,
                        facing=h["obs"][6],
                        code=h["code"],
                        **{f"logit_{a}": v for a, v in zip(ACTIONS, h["scores"], strict=True)},
                    )
                )
            responses.append(
                dict(
                    id=r["id"],
                    group=r["case"],
                    initial_dx=r["dx"],
                    facing=before["facing"],
                    command_string=" ".join(str(q["code"]) for q in r["live_history"]),
                    first_hit=next((e["frame"] for e in ticks if e["event"]["target_hit"]), None),
                )
            )
    for filename, records in (
        ("health.csv", checks),
        ("failure-index.csv", failures),
        ("ppo-logits.csv", decisions),
        ("ppo-actions.csv", responses),
    ):
        csv_file(out / filename, records)
    with np.load(WEIGHTS) as w:
        ablate = stress(dict(w), out)
    result = dict(
        preparation=start_check(out),
        ablation=ablate,
        failures=Counter(r["category"] for r in failures),
        id_checks=len(checks),
        ppo_distinct_actions=len({r["command_string"] for r in responses}),
    )
    write(out / "diagnostics.json", result)
    print(result)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=type(DATA), default=DATA / "results")
    run(p.parse_args().out)
