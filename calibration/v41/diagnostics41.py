"""Post-freeze checks. No policy selection or score changes."""

from common41 import OUT, OLD, CFG, read, rows, csvout
import torch
import numpy as np
import csv
from batch41 import prepare, paired, subset, legal, Runner, Agent, loadnet, L, Engine, OldEngine
from online41 import CODES
from sim41 import models, roll
from seal41 import verify
from teacher import choices


def csvread(p):
    with p.open(encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def stress(folder, device):
    cases = read(CFG / "stress.json")
    speeds = read(CFG / "stress-speeds.json")
    ref = csvread(OUT / "review/base.csv")
    tabs = []
    for old in (True, False):
        base = prepare(cases, device, 240801, old=old, speeds=speeds)
        if old:
            idx = legal(base).nonzero().flatten()
            chosen = [cases[i] for i in idx.tolist()]
            assert len(chosen) == 295
        bank = paired(subset(base, idx))
        if old:
            slots = bank[2]
        assert torch.equal(slots, bank[2])
        assert legal(bank).all()
        net = models()
        for policy in ("model", "ppo4", "guard") if old else ("model", "ppo4", "guard", "agent"):
            a = roll(bank, policy, net, verify()["extra"], old, device, detailed=False)
            for i, r in enumerate(a):
                s = r["summary"]
                row = dict(
                    version="v4" if old else "v41",
                    prefix=chosen[i // 2]["name"],
                    binding=("near", "far")[i % 2],
                    slot=r["slot"],
                    policy=policy,
                    cd=round(r["initial"]["cd"] * 42),
                    **{
                        k: s[k]
                        for k in (
                            "clean",
                            "kill",
                            "loss",
                            "frames",
                            "miss",
                            "casts",
                            "attack_requests",
                            "attack_starts",
                            "dash_requests",
                            "dash_starts",
                            "ineffective",
                            "b1",
                            "full",
                            "first_damage",
                        )
                    },
                )
                tabs.append(row)
                if old:
                    z = ref[("model", "guard", "ppo4").index(policy) * 590 + (i % 2) * 295 + i // 2]
                    assert z["prefix"] == row["prefix"] and z["binding"] == row["binding"]
                    for key in ("clean", "frames", "loss", "miss", "dash_requests"):
                        assert int(z[key]) == row[key], (row, z)
            current = tabs[-590:]
            print(
                "stress",
                old,
                policy,
                [sum(t[k] for t in current) for k in ("clean", "loss", "miss", "dash_requests")],
                flush=True,
            )
    csvout(folder / "stress.csv", tabs)


def regress(folder, device):
    order = sorted(
        [q for q in read(OLD / "order.json") if q["policy"] == "ppo"],
        key=lambda q: (q["rep"], q["name"]),
    )
    ids = [18, 68, 87]
    targets = [next(i for i, t in enumerate(order) if t["id"] == j) for j in ids]
    live = read(OLD / "live/session.json")["trials"]
    tracks = [
        [d for d in rows(OLD / "live" / live[j]["file"]) if d["kind"] == "frame"] for j in ids
    ]
    limit = max(map(len, tracks))
    out = []
    keys = torch.tensor(
        [[f["cmd"] for f in v] + [0] * (limit - len(v)) for v in tracks], device=device
    ).T
    for old in (True, False):
        bank = prepare(
            [q["start"] for q in order],
            device,
            8001,
            old=old,
            speeds=read(OLD / "results/speeds.json")["speeds"],
        )
        bank = subset(bank, torch.tensor(targets, device=device))
        e = (OldEngine if old else Engine)(len(tracks), device, repeat=1)
        e.load(bank)
        log = torch.cat([e.tick(a).clone() for a in keys], 1).cpu().numpy()
        closed = list(roll(bank, "model", models(), False, old, device))
        for i, t in enumerate(tracks):
            n = min(len(t), int(log[i, :, 0].sum()))
            a = closed[i]
            s = a["summary"]
            x = abs(log[i, :n, 2] / 1000 - 5 - np.array([z["x"] for z in t[:n]]))
            mismatch = next(
                (
                    j + 1
                    for j, (r, k) in enumerate(zip(t, a["frames"], strict=False))
                    if r["cmd"] != k["cmd"]
                ),
                None,
            )
            y = np.where(x > 0.005)[0]
            out.append(
                dict(
                    id=ids[i],
                    version="v4" if old else "v41",
                    matched_frames=n,
                    fixed_first_dx=int(y[0]) + 1 if y.size else None,
                    fixed_mae=float(x.mean()),
                    fixed_first_hit=next(
                        (j + 1 for j, q in enumerate(log[i]) if q[15 + 11 * a["slot"]]), None
                    ),
                    first_command_gap=mismatch,
                    first_hit=s["first_hit"],
                    kill=s["kill_frame"],
                    loss=s["loss"],
                    real_first_hit=live[ids[i]]["summary"]["first_hit"],
                    real_kill=len(t),
                )
            )
    csvout(folder / "old-three.csv", out)


def verify_demos(folder, device):
    with np.load(OUT / "teacher/demos.npz", allow_pickle=False) as z:
        bank = tuple(torch.as_tensor(z[k], device=device) for k in ("physical", "aux", "target"))
        labels = torch.tensor(z["label"], device=device).T
        game = Runner(bank, device)
        r = game.run(Agent().to(device), forced=labels, raw=True)
        assert np.array_equal(r["totals"].cpu().numpy(), z["outcomes"])
        np.testing.assert_allclose(r["obs"][:, :4].cpu().numpy(), z["obs"], atol=1e-5)
        assert r["totals"][:, 0].all()
    # Failure repair on seen training prefixes is descriptive and is never a holdout.
    summary = []
    for name in ("model", "agent", "safe-2179", "nobc-2179"):
        net = (
            Agent().to(device)
            if name == "model"
            else loadnet(
                (OUT / "model" if name == "agent" else OUT / "train" / name) / "agent.pt", device
            )
        )
        r = game.run(net, enabled=name != "agent" or verify()["extra"])
        result = r["totals"].view(-1, 3, 10)
        items = read(OUT / "teacher/search.json")
        failures = torch.tensor(
            [x["original"][0][0] == 0 for x in items if x["accepted"]], device=device
        )
        summary.append(
            dict(
                model=name,
                n=len(result),
                initial_failures=int(failures.sum()),
                recovered=int(result[failures, 0, 0].sum()),
                stable=int(result[failures, :, 0].all(1).sum()),
                clean=int(result[:, :, 0].sum()),
                all_three=int(result[:, :, 0].all(1).sum()),
            )
        )
    csvout(folder / "imitation.csv", summary)
    print(summary, flush=True)


def search_blind(folder, device):
    q = read(CFG / "blind.json")
    packs = [
        paired(prepare(q, device=device, seed=z)) for z in read(CFG / "protocol.json")["sim_seeds"]
    ]
    bank = tuple(torch.cat(v) for v in zip(*packs, strict=True))
    rows = []
    labels = choices(device)
    size = 6
    glyph = torch.tensor(CODES, device=device)
    e = Engine(6561 * size, device, repeat=4)
    for k in range(0, len(bank[0]), size):
        idx = torch.arange(k, k + size, device=device).repeat_interleave(6561)
        e.load(bank, idx)
        for a in labels:
            e.tick(glyph[a].repeat(size))
        ok = (e.s[:, L.HP] == 100).view(size, 6561)
        for i, val in enumerate(ok.sum(1).tolist()):
            j = k + i
            rows.append(
                dict(
                    name=q[j // 2 % len(q)]["name"],
                    binding=("near", "far")[j % 2],
                    rep=1 + j // (2 * len(q)),
                    valid_16=val,
                    total=6561,
                )
            )
    csvout(folder / "blind-16.csv", rows)
    print("blind unavoidable", sum(not r["valid_16"] for r in rows))


def all_checks(folder, device):
    verify()
    regress(folder, device)
    verify_demos(folder, device)
    search_blind(folder, device)
    stress(folder, device)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        all_checks(OUT / "results", "cuda")
