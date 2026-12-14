"""Evaluate with the deployment NumPy path, against the same batch of physical states."""

import gzip, json
import numpy as np
import torch
from common51 import CFG, OUT, OLD, read, rows, write, verify, csvread, csvout, keyhash
from policy51 import policies, decision, CODES, alternate
from batch51 import Priority, prepare, gather, join, legal, L
from score51 import score
from evaluate import init, unpack


def alternate_net(net, t):
    if t.get("arm") == "hold_active":
        return net | dict(opening=net["active"])
    if t.get("arm") == "cost_active":
        return net | dict(margin=0.35)
    return net


def starts(device, pressure=False):
    from common51 import validate

    label = "handover" if pressure == "handover" else "pressure"
    spec = verify()
    if pressure:
        spec = read(OUT / (label + "-lock.json"))
        validate(spec["files"])
    cases = read(OUT / (label + "-programs.json") if pressure else CFG / "blind.json")
    order = read(OUT / (label + "-order.json" if pressure else "order.json"))
    banks = []
    idx = {}
    n = 0
    for rep, seed in enumerate(spec["sim_seeds"], 1):
        for lead in (0, 16):
            q = [c | dict(keys=c["keys"][: len(c["keys"]) - lead]) for c in cases]
            # Keep the same physical row and generator state for early vs. normal.
            b = prepare(q, device, seed)
            for j, c in enumerate(cases):
                idx[c["name"], rep, lead] = n + j
            banks.append(b)
            n += len(cases)
    indices = torch.tensor([idx[t["name"], t["rep"], t["lead"]] for t in order], device=device)
    bank = gather(join(banks), indices)
    for t in order:
        q = next(c for c in cases if c["name"] == t["name"])
        assert t["hash"] == keyhash(q["keys"][: len(q["keys"]) - t["lead"]])
    return bank, order


def unpack_trace(trace, t):
    frames = []
    for v in trace:
        if not v[0]:
            break
        r = unpack(v, 0)
        r.update(
            before=int(v[33]),
            after=int(v[34]),
            kills=int(v[35]),
            cd=int(v[36]) / 42,
            window=int(v[37]),
            uses=int(v[38]),
            dealt=[int(v[15]), int(v[26])],
            foreign=[],
        )
        frames.append(r)
        if t["policy"] == "idle" and r["loss"]:
            break
    return frames


def launch(bank, order, device, backend="warp"):
    n = len(order)
    e = Priority([], n, bank=bank, device=device, backend=backend, auto=False, repeat=4)
    e.reset(torch.arange(n, device=device))
    e.limits.copy_(torch.tensor([r["limit"] for r in order], device=device))
    e.done.copy_(~legal(bank))
    return e


def cpu_reference_input(env, previous_x):
    """Mirror CUDA's float32 scalar normalization for offline CPU replay.

    CUDA uses multiplication by a rounded reciprocal for these divisions.
    Read the live batch's integer observables, never archived observations.
    The first 36 columns feed into the next history via Priority.step.
    """
    if env.device.type != "cpu" or env.repeat != 4:
        raise ValueError("Only the four-frame CPU reference uses this transform")
    s = env.engine.s
    w = env.engine.w
    x = env.obs

    def mul(num, den):
        return num.float() * float(np.float32(1.0 / den))

    x[:, 0] = mul(s[:, L.HP], 100)
    mode = s[:, L.MODE]
    x[:, 6] = torch.where(
        mode == 1,
        mul(s[:, L.AGE], 36),
        torch.where(
            mode == 2,
            mul(s[:, L.AGE], 30),
            torch.where(s[:, L.DASH] > 0, mul(24 - s[:, L.DASH], 24), 0.0),
        ),
    )
    # Only living rows get another decision. Their previous window had 4 ticks.
    if previous_x is not None:
        vx = (s[:, L.X] - previous_x).float() * 0.06 / 4
        x[:, 7] = mul(vx, 5).clamp(-1.0, 1.0)
    a, b = mul(s[:, L.BHP], 41), mul(s[:, L.HP2], 41)
    first = env.engine.slots == 0
    x[:, 13] = torch.where(first, a, b)
    x[:, 25] = torch.where(first, b, a)
    x[:, 72] = mul(s[:, L.DCD], 42)
    x[:, 73] = mul(w[:, 9], 24)


@torch.no_grad()
def run(folder, device="cpu", compare=False, pressure=False):
    net = policies()
    bank, order = starts(device, pressure)
    n = len(order)
    e = launch(bank, order, device)
    if compare:
        rust = launch(tuple(x.cpu() for x in bank), order, "cpu", "rust")
    idle = torch.tensor([t["policy"] == "idle" for t in order], device=device)
    logs = []
    calls = [[] for _ in order]
    previous_x = None
    for j in range(0, max(t["limit"] for t in order), 4):
        live = (~e.done).cpu().numpy()
        if not live.any():
            break
        if device == "cpu":
            cpu_reference_input(e, previous_x)
            previous_x = e.engine.s[:, L.X].clone()
        x = e.obs.cpu().numpy().copy()
        slots = e.engine.slots.cpu().tolist()
        age = e.age.cpu().tolist()
        options = np.zeros(n, bool)
        keys = np.zeros(n, np.int64)
        for i in np.flatnonzero(live):
            c = decision(x[i], order[i]["policy"], alternate_net(net, order[i]), j == 0, age[i])
            options[i] = c["swap"]
            keys[i] = c["category"]
            b = slots[i]
            k = b ^ int(c["swap"])
            calls[i].append(
                dict(
                    t=j,
                    prior=b,
                    selected=k,
                    active=bool(j and c["swap"]),
                    age=age[i],
                    candidates=[b, 1 - b],
                    chosen_id=k,
                    obs=x[i].tolist(),
                    **c,
                )
            )
        vote = torch.as_tensor(options, device=device)
        act = torch.as_tensor(keys, device=device)
        e.choose(vote)
        expected = x.copy()
        expected[options] = alternate(x[options])
        np.testing.assert_allclose(e.obs.cpu().numpy(), expected, atol=1e-6)
        new, r, t, u, m = e.step(act)
        logs.append(m["log"].clone())
        e.done |= idle & (m["loss"] > 0)
        if compare:
            rust.choose(vote.cpu())
            x2, r2, t2, u2, p = rust.step(act.cpu())
            rust.done |= idle.cpu() & (p["loss"] > 0)
            for a, b in [
                (p["log"], m["log"]),
                (e.engine.s, rust.engine.s),
                (e.engine.w, rust.engine.w),
                (e.engine.slots, rust.engine.slots),
                (e.age, rust.age),
                (e.switches, rust.switches),
                (t, t2),
                (u, u2),
            ]:
                assert torch.equal(a.cpu(), b.cpu()), j
            torch.testing.assert_close(new.cpu(), x2, atol=1e-5, rtol=1e-5)
            torch.testing.assert_close(r.cpu(), r2)
    tape = torch.cat(logs, 1).cpu().numpy()
    s, w, near = [x.cpu().numpy() for x in bank]
    valid = legal(bank).cpu().tolist()
    answers = []
    prefix = "handover-sim" if pressure == "handover" else ("pressure-sim" if pressure else "sim")
    with gzip.open(folder / (prefix + ".jsonl.gz"), "wt", encoding="utf8", compresslevel=4) as fp:
        for i, ticket in enumerate(order):
            initial = init(s[i], w[i], 0)
            initial.update(
                cd=int(s[i, L.DCD]) / 42,
                face=int(s[i, L.FACE]),
                window=int(w[i, 9]),
                uses=int(w[i, 18]),
            )
            q = calls[i]
            slot = q[0]["selected"] if q else int(near[i])
            frames = unpack_trace(tape[i], ticket)
            reason = None if valid[i] else "invalid_start"
            if ticket["policy"] == "idle" and frames and frames[-1]["loss"]:
                reason = "exposed"
            stats = score(slot, frames, q, ticket["limit"], ticket["lead"], reason)
            entry = ticket | dict(
                near=int(near[i]),
                slot=slot,
                ids=[0, 1],
                summary=stats,
                speed=[int(w[i, 7]), int(w[i, 17])],
                reason=reason,
            )
            fp.write(
                json.dumps(
                    entry | dict(initial=initial, frames=frames, decisions=q),
                    separators=(",", ":"),
                    allow_nan=False,
                )
                + "\n"
            )
            answers.append(entry)
    write(folder / (prefix + ".json"), answers)
    for p in sorted({t["policy"] for t in order}):
        group = [t["summary"] for t in answers if t["policy"] == p and t["cohort"] == "blind"]
        if group:
            print(
                "sim",
                p,
                len(group),
                [
                    sum(z[k] for z in group)
                    for k in ("clean", "kill", "loss", "active", "unchanged", "miss", "technical")
                ],
            )
    return answers


def review(folder, device):
    from batch51 import Batch
    from common51 import ROOT

    cases = read(ROOT / "configs/v5/final.json")
    bank = join(
        [prepare(cases, device, seed=z) for z in read(OLD / "final-lock.json")["sim_seeds"]]
    )
    mask = legal(bank).cpu().tolist()
    b = Batch(bank, device=device)
    ref = csvread(OUT / "review/switch_probe.csv")
    records = []
    for name in ("near", "far", "nearest_live", "low_hp", "warning"):
        actual = b.play(name).cpu().tolist()
        for j, arr in enumerate(actual):
            if not mask[j]:
                continue
            row = dict(
                case=cases[j % len(cases)]["name"],
                rep=1 + j // len(cases),
                strategy=name,
                kill=arr[0],
                clean=arr[1],
                loss=arr[2],
                whiffs=arr[4],
                frames=arr[3],
                active_switches=arr[8],
                forced_switches=arr[10],
                dashes=arr[7],
                timeout=int(not arr[0] and arr[3] == 720),
            )
            assert {k: str(x) for k, x in row.items()} == ref[len(records)], (
                row,
                ref[len(records)],
            )
            records.append(row)
    csvout(folder / "review-replayed.csv", records)
    print("review reproduced", len(records))


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        review(OUT / "results", "cuda")
        run(OUT / "results", "cuda", True)
