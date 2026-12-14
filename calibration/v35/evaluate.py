"""Prespecified test, run once before freezing. Tuning sees development only."""

import json
import time

import numpy as np
import torch
from plan import CFG, DEVELOP, HELD, OUT
from train import Agent, write

from skulgym.first_hit.interface import ACTIONS, FEATURES, OUTCOMES, controller, numpy_policy
from skulgym.first_hit.task import TRACE, FirstHit


def tune():
    # Tune the delay and range only on simulated development prefixes.
    options = [("fixed", i) for i in range(17)] + [("rule", i / 100) for i in range(65, 211, 5)]
    n = len(options) * len(DEVELOP)
    e = FirstHit(DEVELOP, n, auto=False, device="cuda")
    x = e.reset(torch.arange(n, device="cuda") % len(DEVELOP))
    status = torch.zeros(n, device="cuda", dtype=torch.long)
    misses = torch.zeros_like(status)
    param = torch.tensor([v for _, v in options], device="cuda").repeat_interleave(len(DEVELOP))
    timed = (torch.arange(n, device="cuda") // len(DEVELOP)) < 17
    for j in range(24):
        schedule = torch.where(j < param, 2, torch.where((j - param) % 6 == 0, 3, 0))
        dx = x[:, 0] * 4
        move = (dx.abs() > param) | ((dx * x[:, 6] < 0) & (dx.abs() > 0.35))
        ac = torch.where(timed, schedule, torch.where(move, torch.where(dx > 0, 2, 1), 3)).long()
        x, _, _, _, info = e.step(ac)
        status += info["status"]
        misses += info["whiff"]
    rows = []
    for k, (name, v) in enumerate(options):
        sl = slice(k * len(DEVELOP), (k + 1) * len(DEVELOP))
        rows.append(
            dict(
                policy=name,
                param=v,
                success=int((status[sl] == 1).sum()),
                n=len(DEVELOP),
                whiffs=int(misses[sl].sum()),
                mean_frames=float(e.age[sl].float().mean()),
            )
        )

    def best(tag):
        return max(
            (r for r in rows if r["policy"] == tag),
            key=lambda r: (r["success"], -r["whiffs"], -r["mean_frames"]),
        )["param"]

    return dict(walk_decisions=best("fixed"), reach=best("rule")), rows


def schedule():
    plan = json.loads((CFG / "protocol.json").read_text())
    assert plan["holdout"] == HELD
    rng = np.random.default_rng(plan["order_seed"])
    runs = []
    for r in range(1, plan["replicas"] + 1):
        block = [
            dict(case=i, name=case["name"], policy=tag, rep=r, rng_seed=int(rng.integers(2**31)))
            for i, case in enumerate(HELD)
            for tag in plan["baselines"]
        ]
        rng.shuffle(block)
        runs.extend(block)
    return [dict(id=j, **record) for j, record in enumerate(runs)]


def unpack(raw):
    ticks = []
    for block in raw:
        for line in block:
            if line[-1]:
                ticks.append(dict(zip(TRACE, line, strict=True)))
    return ticks


def simulate(rows, settings, weights, device="cuda", backend="warp", forced=None, actor=None):
    n = len(rows)
    env = FirstHit(HELD, n, device=device, backend=backend, auto=False, trace=True)
    indices = torch.tensor([q["case"] for q in rows], device=device)
    x = env.reset(indices)
    history = [[] for _ in rows]
    random = [np.random.default_rng(q["rng_seed"]) for q in rows]
    state_before = env.env.state.cpu().tolist()
    largest = 0.0
    compared = 0
    differences = 0
    result = torch.zeros(n, dtype=torch.long, device=device)
    tables = []
    for j in range(24):
        cpu = x.cpu().numpy()
        active = result.cpu().tolist()
        commands = []
        if actor is not None:
            with torch.no_grad():
                p = actor.pi(x).cpu().numpy()
        for k, row in enumerate(rows):
            if active[k]:
                commands.append(0)
                continue
            ac, logits = controller(row["policy"], cpu[k], j, random[k], settings, weights)
            if row["policy"] == "ppo" and actor is not None:
                compared += 1
                largest = max(largest, float(abs(p[k] - logits).max()))
                differences += int(p[k].argmax() != ACTIONS.index(ac))
            if forced is not None:
                if j >= len(forced[k]):
                    commands.append(0)
                    continue
                ac = forced[k][j]
            history[k].append(dict(decision=j, obs=cpu[k].tolist(), scores=logits, code=ac))
            commands.append(ACTIONS.index(ac))
        x, _, _, _, info = env.step(torch.tensor(commands, device=device))
        tables.append(info["ticks"])
        result += info["status"]
    logs = torch.stack(tables, 1).cpu().tolist()
    out = []
    for k, row in enumerate(rows):
        ticks = unpack(logs[k])
        if forced is not None:
            ticks = ticks[: len(forced[k]) * 4]
        out.append(
            row
            | dict(
                status=OUTCOMES[int(ticks[-1]["status"])],
                history=history[k],
                start_state=state_before[k],
                ticks=ticks,
                age=ticks[-1]["age"],
            )
        )
    return out, dict(compared=compared, argmax_disagreement=differences, max_abs_error=largest)


def main():
    folder = OUT / "training"
    if (OUT / "freeze.json").exists() or (OUT / "sim.json").exists():
        raise FileExistsError("original test exists")
    model = Agent()
    saved = torch.load(folder / "agent.pt", map_location="cuda", weights_only=True)
    model.load_state_dict(saved["model"])
    model.eval()
    with np.load(folder / "actor.npz", allow_pickle=False) as w:
        weights = dict(w)
    settings, grid = tune()
    rows = schedule()
    write(OUT / "dev-grid.json", grid)
    write(
        OUT / "evaluation.json",
        dict(
            params=settings, runs=rows, actions=ACTIONS, features=FEATURES, revision="first-hit/1"
        ),
    )
    sim, parity = simulate(rows, settings, weights, actor=model)
    assert not parity["argmax_disagreement"] and parity["compared"] > 0
    report = {}
    for name in ("uniform", "fixed", "rule", "ppo"):
        trials = [q for q in sim if q["policy"] == name]
        report[name] = dict(n=len(trials), success=sum(t["status"] == "success" for t in trials))
    write(OUT / "sim.json", sim)
    write(OUT / "sim-summary.json", dict(results=report, parity=parity, finished=time.time()))
    print(settings, report, parity)
    # Demonstrate counterfactual distance sensitivity with all other fields held fixed.
    x = np.repeat(np.array(sim[0]["history"][0]["obs"], np.float32)[None], 55, axis=0)
    x[:, 0] = np.linspace(-1.2, 5.0, len(x)) / 4
    x[:, 1] = abs(x[:, 0])
    x[:, 6] = 1
    p = numpy_policy(weights, x)
    write(
        OUT / "distance-probe.json",
        [
            dict(dx=float(a[0] * 4), action=ACTIONS[b.argmax()], scores=b.tolist())
            for a, b in zip(x, p, strict=True)
        ],
    )


if __name__ == "__main__":
    main()
