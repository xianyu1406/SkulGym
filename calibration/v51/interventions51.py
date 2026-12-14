"""Post-lock, exact-state interventions on the simulation only. No policy update."""

import numpy as np
import torch
from common51 import CFG, OUT, read, rows, write, csvout, verify
from batch51 import (
    Batch,
    Priority,
    legal,
    Selector,
    high_actor,
    gather,
    greedy,
    statistics,
    pair_features,
    margin_for,
)
from policy51 import HYSTERESIS, CODES
from evaluation51 import starts
from teacher51 import pack


def choose_ids(order):
    return [t["id"] for t in order if t["cohort"] == "blind" and t["policy"] == "active"]


def collect(bank, records, device):
    n = len(records)
    e = Priority([], n, bank=bank, device=device, auto=False)
    e.reset(torch.arange(n, device=device))
    e.done.copy_(~legal(bank))
    data = []
    seq = []
    bases = []
    meta = []
    for j in range(max(len(r["decisions"]) for r in records)):
        entries = [r["decisions"][j] if j < len(r["decisions"]) else None for r in records]
        ids = [i for i, d in enumerate(entries) if d and all(d["available"])]
        if ids:
            ix = torch.tensor(ids, dtype=torch.long, device=device)
            states = pack(e.save(), ix)
            data.append(states)
            for i in ids:
                entry = entries[i]
                meta.append(
                    dict(
                        id=records[i]["id"],
                        name=records[i]["name"],
                        rep=records[i]["rep"],
                        tick=4 * j,
                        opening=j == 0,
                        selected_swap=entry["swap"],
                        prior=entry["prior"],
                        selected=entry["selected"],
                        keep_key=entry["choices"][0],
                        swap_key=entry["choices"][1],
                        changed=entry["changes_key"],
                    )
                )
            np.testing.assert_allclose(
                states["history"]["obs"].cpu().numpy(),
                [entries[i]["obs"] for i in ids],
                atol=0.00001,
            )
        vote = torch.tensor([d["swap"] if d else False for d in entries], device=device)
        code = torch.tensor([d["category"] if d else 0 for d in entries], device=device)
        e.choose(vote)
        e.step(code)
    combined = dict(
        arena=tuple(torch.cat(q) for q in zip(*(s["arena"] for s in data), strict=True)),
        history={k: torch.cat([s["history"][k] for s in data]) for k in data[0]["history"]},
        rng=data[0]["rng"],
    )
    return combined, meta


def ablate(bank, net, margin, device, folder):
    runner = Batch(bank, device=device)
    mask = legal(bank)
    output = []
    for mode in (
        "as_deployed",
        "same_open_hold",
        "free",
        "small_cost",
        "no_cues",
        "no_closing",
        "no_cd",
        "near",
    ):
        e = runner.env
        e.reset(runner.ix)
        total = torch.zeros(runner.n, 14, dtype=torch.long, device=device)
        for _ in range(180):
            opening = e.time == 0
            obs = e.obs.clone()
            if mode == "no_cues":
                for p in (0, 36):
                    obs[:, p + 11] = 0
                    obs[:, p + 18 : p + 23] = 0
                    obs[:, p + 30 : p + 35] = 0
            if mode == "no_closing":
                obs[:, 36:72] = 0
            if mode == "no_cd":
                obs[:, 3] = 0
                obs[:, 72:76] = 0
            m = {"free": 0.0, "small_cost": HYSTERESIS}.get(mode, margin)
            vote = greedy(
                "near" if mode == "near" else net, obs, e.age, opening, m, mode == "same_open_hold"
            )
            before = runner.low(e.obs).argmax(1)
            sw = e.choose(vote)
            act = runner.low(e.obs).argmax(1)
            _, _, _, _, r = runner.step(act)
            valid = r["elapsed"] > 0
            log = r["log"]
            total += torch.stack(
                (
                    r["killed"],
                    r["clean"],
                    r["loss"],
                    r["elapsed"],
                    r["miss"],
                    (log[:, :, 7] > 0).sum(1),
                    (act >= 6) & valid,
                    (log[:, :, 6] == 7).sum(1),
                    sw,
                    sw & (act == before),
                    r["switched"],
                    (log[:, :, 15].gt(0) & log[:, :, 26].gt(0)).sum(1),
                    opening & vote,
                    ((act >= 3) & (act < 6)) & valid,
                ),
                1,
            )
            if bool(e.done.all()):
                break
        for i, row in enumerate(total.cpu().tolist()):
            output.append(
                dict(
                    mode=mode,
                    row=i,
                    valid=bool(mask[i]),
                    **dict(
                        zip(
                            "kill clean loss frames miss casts requests dashes switches unchanged forced multi initial_far attacks".split(),
                            row,
                            strict=True,
                        )
                    ),
                )
            )
    csvout(folder / "mechanism.csv", output)
    return output


@torch.no_grad()
def run(folder, device):
    lock = verify()
    bank, order = starts(device)
    ids = choose_ids(order)
    bank = gather(bank, torch.tensor(ids, device=device))
    records = [
        r
        for r in rows(folder / "sim.jsonl.gz")
        if r["policy"] == "active" and r["cohort"] == "blind"
    ]
    assert [r["id"] for r in records] == ids
    state, meta = collect(bank, records, device)
    runner = Batch(state["arena"], len(meta) * 2, device=device)
    shared = high_actor(OUT / "model/active.pt", device)
    margin = read(OUT / "model/contract.json")["margin"]
    doubled = pack(state, torch.arange(len(meta), device=device).repeat_interleave(2))
    e = runner.env
    e.load(doubled)
    costs = torch.zeros(e.n, 8, dtype=torch.long, device=device)
    inputs = []
    for j in range(180):
        vote = (runner.ix % 2 == 1) if j == 0 else greedy(shared, e.obs, e.age, e.time == 0, margin)
        active = e.choose(vote)
        key = runner.low(e.obs).argmax(1)
        _, _, _, _, r = runner.step(key)
        log = r["log"]
        valid = r["elapsed"] > 0
        inputs.append(torch.where(valid, key, -1))
        costs += torch.stack(
            (
                r["killed"],
                r["clean"],
                r["loss"],
                r["elapsed"],
                r["miss"],
                (log[:, :, 7] > 0).sum(1),
                active,
                (log[:, :, 15].gt(0) & log[:, :, 26].gt(0)).sum(1),
            ),
            1,
        )
        if bool(e.done.all()):
            break
    y = costs.reshape(-1, 2, 8).cpu().tolist()
    commands = torch.stack(inputs, 1).reshape(len(meta), 2, -1).cpu().numpy()
    original = {r["id"]: r for r in records}
    for k, (m, (a, b)) in enumerate(zip(meta, y, strict=True)):
        observed = original[m["id"]]
        sel = int(m["selected_swap"])
        t = m["tick"]
        result = y[k][sel]
        assert result[3] + t == observed["summary"]["frames"]
        assert result[2] == sum(r["loss"] for r in observed["frames"][t:])
        replayed = [i for i in commands[k, sel] if i >= 0]
        assert replayed == [d["category"] for d in observed["decisions"][t // 4 :]]
        delta = np.flatnonzero(commands[k, 0] != commands[k, 1])
        m["first_key_difference"] = int(delta[0]) * 4 if len(delta) else None
        m["any_key_difference"] = bool(len(delta))
        for arm, row in zip(("hold", "swap"), (a, b), strict=True):
            m.update(
                {
                    arm + "_" + key: val
                    for key, val in zip(
                        "kill clean loss frames miss casts switches multi".split(), row, strict=True
                    )
                }
            )

        def orderkey(x):
            return (-x[0], -x[1], x[2], x[3], x[4])

        m["preference"] = (
            "hold" if orderkey(a) < orderkey(b) else "swap" if orderkey(b) < orderkey(a) else "tie"
        )
        m["frame_gain_if_switch"] = a[3] - b[3]
        m["loss_avoided_if_switch"] = a[2] - b[2]
    csvout(folder / "interventions.csv", meta)
    mechanism = ablate(bank, shared, margin, device, folder)
    for row in mechanism:
        if row["mode"] == "as_deployed" and row["valid"]:
            s = records[row["row"]]["summary"]
            assert (s["frames"], s["loss"], s["active"]) == (
                row["frames"],
                row["loss"],
                row["switches"],
            )
    print(
        "matched exact decision branches",
        len(meta),
        sum(m["selected_swap"] and not m["opening"] for m in meta),
    )


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        run(OUT / "results", "cuda")
