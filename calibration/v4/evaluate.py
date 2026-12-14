"""Matched independent simulation with per-actor events and exact input interventions."""

import numpy as np
import torch
from design import OUT, ROOT, partitions, write
from judge import assess, mask_cues, read, summarize

from skulgym.duel.core import Engine, L, prepare
from skulgym.duel.env import features
from skulgym.duel.signals import WIDTH, action
from skulgym.first_hit.interface import ACTIONS

OLD = ROOT / "reports-v3.5/training/actor.npz"


def unpack(r, slot):
    a = r.tolist()
    actors = []
    contacts = []
    casts = []
    for k in (slot, 1 - slot):
        x, hp, age, dirn, hit, cast, tryhit, dodge, loss, interrupt, serial = a[
            11 + 11 * k : 22 + 11 * k
        ]
        actors.append(
            dict(
                id=k,
                x=x / 1000 - 5,
                hp=hp,
                wind=0 < age <= 45,
                phase=age,
                seq=serial,
                dir=dirn,
                cancel=interrupt,
                hit=hit,
            )
        )
        if cast:
            casts.append((k, serial))
        if tryhit:
            contacts.append((k, serial, loss, dodge, False))
    return dict(
        cmd=a[1],
        x=a[2] / 1000 - 5,
        y=a[3] / 1000,
        hp=a[4],
        face=a[5],
        began=a[6],
        cast=a[7],
        dash=a[6] == 7,
        safe=a[8],
        mode=a[9],
        actors=actors,
        enemy_casts=casts,
        contacts=contacts,
        deal=actors[0]["hit"],
        any_hit=bool(a[15] + a[26]),
        loss=a[19] + a[30],
        kill=actors[0]["hit"] > 0 and actors[0]["hp"] == 0,
    )


def init(s, w, slot):
    a = []
    for k in (slot, 1 - slot):
        a.append(
            dict(
                id=k,
                seq=int(w[10 * k + 6]),
                x=float(s[L.X2 if k else L.BX]) / 1000 - 5,
                hp=int(s[L.HP2 if k else L.BHP]),
                phase=int(w[10 * k + 2]),
                wind=bool(0 < w[10 * k + 2] <= 45),
                dir=int(w[10 * k + 4]),
            )
        )
    return dict(x=float(s[L.X]) / 1000 - 5, hp=int(s[L.HP]), actors=a)


def simulate(
    cases,
    names,
    weights,
    repeat=4,
    device="cpu",
    seed=411,
    random=False,
    backend="warp",
    horizon=360,
):
    # A batch consists of one locked actor pair per case and per strategy.
    n = len(cases)
    e = Engine(n, device, backend, repeat, seed)
    bank = prepare(cases, device, backend, vary=random, seed=seed)
    e.load(bank)
    slots = e.slots.cpu().tolist()
    old = dict(np.load(OLD, allow_pickle=False))
    traces = []
    actions = []
    inputs = []
    last = torch.full((n,), -1, device=device, dtype=torch.long)
    velocity = torch.zeros(n, device=device)
    previous = torch.zeros((n, WIDTH), device=device)
    for j in range(0, horizon, repeat):
        f = features(e, last, velocity)
        batch = torch.cat((f, previous), 1).cpu().numpy()
        xx = batch[:, 14] * 4
        legacy = np.column_stack(
            [
                xx / 4,
                abs(xx / 4),
                np.zeros(n),
                batch[:, 12],
                velocity.cpu().numpy() / 5,
                np.full(n, int(j > 0)),
                batch[:, 1],
                np.ones(n),
                *(last.cpu().numpy() == a for a in ACTIONS),
            ]
        ).astype(np.float32)
        keys = []
        for i, name in enumerate(names):
            inp = mask_cues(batch[i]) if name == "no_cue" else batch[i]
            keys.append(action(name, inp, legacy[i], weights, old)[0])
        cmds = torch.tensor(keys, device=device)
        x = e.s[:, L.X].clone()
        trs = e.tick(cmds)
        velocity = (e.s[:, L.X] - x) * (0.06 / repeat)
        previous = f
        last = cmds
        actions.append(keys)
        inputs.append(batch)
        traces.append(trs.clone())
    traces = torch.cat(traces, 1).cpu().numpy()
    start = tuple(x.cpu().numpy() for x in bank)
    rows = []
    for i, (case, name) in enumerate(zip(cases, names, strict=True)):
        initial = init(start[0][i], start[1][i], slots[i])
        steps = [unpack(frame, slots[i]) for frame in traces[i] if frame[0]]
        result = assess(initial, steps, case["exam"])
        length = (len(steps) + repeat - 1) // repeat
        rows.append(
            dict(
                name=case["name"],
                exam=case["exam"],
                policy=name,
                summary=result,
                slot=slots[i],
                initial=initial,
                actions=[a[i] for a in actions[:length]],
                observations=[a[i].tolist() for a in inputs[:length]],
                frames=steps,
            )
        )
    return rows, start


def totals(rows):
    return {
        exam: summarize([r["summary"] for r in rows if r["exam"] == exam])
        for exam in ("A", "ready", "fresh")
    }


def score(m):
    # Weighted by the number of conditions, no online trial enters selection.
    return (
        sum(2 * x["clean"] + 0.5 * x["kill"] - 0.025 * x["loss"] for x in m.values())
        + 1.5 * m["ready"]["clean_counter"]
        + 3 * m["fresh"]["full"]
        + m["A"]["full"]
    )


def evaluate_candidates():
    results = []
    v, _ = partitions()
    for folder in ("ppo4", "ppo2", "response4", "target4"):
        settings = read(OUT / folder / "settings.json")
        repeat = settings["args"]["repeat"]
        weights = dict(np.load(OUT / folder / "actor.npz"))
        cases = v * 8
        rows, _ = simulate(cases, ["ppo"] * len(cases), weights, repeat, seed=13644, random=True)
        m = totals(rows)
        print(
            folder,
            [
                (k, x["clean"], x["active_evade"], x["clean_counter"], x["full"])
                for k, x in m.items()
            ],
            score(m),
            flush=True,
        )
        results.append(dict(model=folder, repeat=repeat, metrics=m, score=score(m)))
    write(OUT / "selection.json", results)
    return results


if __name__ == "__main__":
    evaluate_candidates()
