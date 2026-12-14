"""Matched physical starts for V5 and fixed-frequency closed-loop controllers."""

from shared5 import CFG, OUT, C41, V41, read, actors, rule, inference, CODES, csvout, csvread
import numpy as np
import torch
from skulgym.twin.core import Engine, L
from skulgym.twin.env import Twin


def prepare(cases, device="cuda", seed=740, backend="warp", speeds=None):
    n = len(cases)
    e = Engine(n, device, backend, 1, seed)
    if speeds is None:
        speeds = torch.randint(
            47, 59, (n, 2), generator=torch.Generator().manual_seed(seed), dtype=torch.int32
        )
    e.w[:, [7, 17]] = torch.as_tensor(speeds, device=device, dtype=torch.int32)
    longest = max(len(q["keys"]) for q in cases)
    durations = torch.tensor([len(q["keys"]) for q in cases], device=device)
    commands = torch.tensor(
        [q["keys"] + [0] * (longest - len(q["keys"])) for q in cases],
        device=device,
        dtype=torch.long,
    ).T
    for j, cmd in enumerate(commands):
        e.tick(cmd, (durations > j).int())
    e.lock()
    return e.save()


def gather(bank, index):
    return tuple(t.index_select(0, index) for t in bank)


def join(parts):
    return tuple(torch.cat(v) for v in zip(*parts, strict=True))


def legal(b):
    return (b[0][:, L.HP] == 100) & (b[0][:, L.HP2] > 0) & (b[0][:, L.BHP] > 0)


def pair(b):
    s, w, v = b
    return (
        s.repeat_interleave(2, 0),
        w.repeat_interleave(2, 0),
        torch.stack((v, 1 - v), 1).flatten(),
    )


def controls(x, names, weights):
    actions = np.zeros(len(names), np.int64)
    for name in sorted(set(names)):
        where = np.flatnonzero(names == name)
        y = x[where]
        if name == "guard":
            actions[where] = [CODES.index(rule(v)) for v in y]
        else:
            if name == "frozen":
                y[:, 72:] = 0
            actions[where] = inference(weights[name], y).argmax(1)
    return actions


@torch.no_grad()
def rollout(bank, names, limits, device, backend="warp", differential=False):
    n = len(names)
    kinds = np.array(names)
    net = actors("candidate" in names)
    env = Twin([], n, device, bank=bank, backend=backend, auto=False)
    obs = env.reset(torch.arange(n, device=device))
    env.limits.copy_(torch.as_tensor(limits, device=device))
    if differential:
        other = Twin([], n, "cpu", bank=tuple(t.cpu() for t in bank), backend="rust", auto=False)
        other.reset(torch.arange(n))
        other.limits.copy_(env.limits.cpu())
    tape = []
    xs = []
    cmds = []
    for i in range(0, max(limits), 4):
        x = obs.cpu().numpy().copy()
        a = controls(x, kinds, net)
        xs.append(x)
        cmds.append(np.asarray(CODES)[a])
        obs, r, t, u, m = env.step(torch.as_tensor(a, device=device))
        if differential:
            o2, r2, t2, u2, m2 = other.step(torch.as_tensor(a))
            for v, w in [
                (m["log"], m2["log"]),
                (env.engine.s, other.engine.s),
                (env.engine.w, other.engine.w),
                (env.engine.slots, other.engine.slots),
                (t, t2),
                (u, u2),
            ]:
                assert torch.equal(v.cpu(), w), (i, "Rust mismatch")
            torch.testing.assert_close(obs.cpu(), o2, rtol=1e-5, atol=1e-5)
            torch.testing.assert_close(r.cpu(), r2)
        tape.append(m["log"].clone())
    return torch.cat(tape, 1).cpu().numpy(), np.stack(xs, axis=1), np.stack(cmds, axis=1)


def review(folder, device="cuda", diff=True):
    packs = []
    ids = []
    for group, q, seeds in [
        ("main", read(C41 / "blind.json"), read(C41 / "protocol.json")["sim_seeds"]),
        ("cold", read(V41 / "extra-lock.json")["initial"], [410051, 410052]),
    ]:
        for j, seed in enumerate(seeds, 1):
            packs.append(pair(prepare(q, device, seed)))
            ids.extend([(group, c["name"], j, b) for c in q for b in ("near", "far")])
    bank = join(packs)
    names = ["frozen"] * len(ids) + ["guard"] * len(ids)
    trace, _, _ = rollout(join([bank, bank]), names, [720] * len(names), device, differential=diff)
    ref = csvread(OUT / "review/sim_two.csv")
    proof = []
    for i, (full, expected) in enumerate(zip(trace, ref, strict=True)):
        label, name, rep, binding = ids[i % len(ids)]
        t = full[full[:, 0] > 0]
        slot = int(t[0, 33])
        frame, other = [
            int(np.flatnonzero(t[:, 12 + 11 * k] == 0)[0]) + 1 for k in (slot, 1 - slot)
        ]
        vals = dict(
            cohort=label,
            case=name,
            rep=rep,
            binding=binding,
            policy="agent" if names[i] == "frozen" else names[i],
            slot=slot,
            first_phase_verified=int(label == "main" or names[i] == "frozen"),
            target_frame=frame,
            other_frame=other,
            switched=int((t[:, 33] != t[:, 34]).any()),
            hp_at_target=t[frame - 1, 4],
            damage_after_target=t[frame:, [19, 30]].sum(),
            final_hp=t[-1, 4],
            total_frames=len(t),
            both_by360=int(max(frame, other) <= 360),
            both_by720=int(max(frame, other) <= 720),
            clean_both=int(t[-1, 4] == 100),
        )
        assert {k: str(v) for k, v in vals.items()} == expected, (i, vals, expected)
        proof.append(vals)
    csvout(folder / "reproduced.csv", proof)
    print(
        "V5 joint simulator matches all", len(proof), "published records. Rust differential", diff
    )


if __name__ == "__main__":
    review(OUT / "results")
