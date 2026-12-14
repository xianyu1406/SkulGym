"""Repeat the identical cold conditions for the other two controllers."""

import gzip, json, csv
from collections import defaultdict
from pathlib import Path
import torch
import numpy as np
from shared5 import OUT, read, write, verify, rows, csvout, sha, actors
from batch5 import rollout, gather, L
from simulation5 import bank_for, init, summary
from audit5 import check_episode
from tables5 import describe, stats, compare


def simulate(folder, device="cpu"):
    tickets = read(OUT / "cold-order.json")
    first, near, base = bank_for("first", device)
    ix = torch.tensor([q["reference"] for q in tickets], device=device)
    bank = gather(first, ix)
    trace, x, cmd = rollout(
        bank,
        [q["policy"] for q in tickets],
        [q["limit"] for q in tickets],
        device,
        differential=device == "cuda",
    )
    s, w, slots = [q.cpu().numpy() for q in bank]
    nearest = near.index_select(0, ix).tolist()
    data = []
    with gzip.open(folder / "cold-sim.jsonl.gz", "wt", encoding="utf8", compresslevel=3) as f:
        for i, q in enumerate(tickets):
            origin = base[q["reference"]]
            assert all(
                origin[key] == q[key]
                for key in ("hash", "name", "split", "rep", "limit", "lead", "binding")
            )
            initial = init(s[i], w[i], 0)
            initial.update(
                cd=int(s[i, L.DCD]) / 42,
                face=int(s[i, L.FACE]),
                window=int(w[i, 9]),
                uses=int(w[i, 18]),
            )
            frames, a = summary(trace[i], int(slots[i]), q["limit"], q["lead"], True)
            d = q | dict(
                slot=int(slots[i]),
                near=int(nearest[i]),
                speed=[int(w[i, 7]), int(w[i, 17])],
                summary=a,
            )
            data.append(d)
            decisions = [
                dict(
                    t=k,
                    code=int(cmd[i, k // 4]),
                    obs=x[i, k // 4].tolist(),
                    slot=int(trace[i, k, 33]),
                )
                for k in range(0, len(frames), 4)
            ]
            f.write(
                json.dumps(
                    d | dict(initial=initial, frames=frames, decisions=decisions),
                    separators=(",", ":"),
                )
                + "\n"
            )
    write(folder / "cold-sim.json", data)
    print("secondary simulated", len(data))


def cold(folder, primary):
    m = read(OUT / "cold/session.json")
    lock = verify("cold")
    assert m["started"] > lock["locked"] and m["freeze"] == sha(OUT / "cold-lock.json")
    assert all(m[k] for k in ("isolated", "removed", "matched", "game_exited", "save_unchanged"))
    assert m["actor"] == m["actor_after"] == lock["frozen"]
    assert m["candidate"] == m["candidate_after"] == lock["candidate"]
    net = actors(True)
    raw = {}
    index = []
    n = 0
    trials = m["trials"]
    sims = rows(folder / "cold-sim.jsonl.gz")
    for t, q in zip(trials, read(OUT / "cold-order.json"), strict=True):
        assert all(t[k] == v for k, v in q.items())
        data, calls, events = check_episode(t, net, "cold")
        n += len(calls)
        raw[t["id"]] = data
        index.append(
            {k: v for k, v in t.items() if k != "summary"} | dict(status=t["summary"]["status"])
        )
    csvout(folder / "cold-index.csv", index)
    write(
        folder / "cold-integrity.json",
        dict(n=len(trials), numpy_checked=n, session={k: v for k, v in m.items() if k != "trials"}),
    )
    joined = []
    table = []
    pairs = []
    diff = []
    for domain, split, records in primary:
        if split != "first":
            continue
        data = [r for r in records if r["split"] == "legacy"]
        if domain == "live":
            data += [describe(t, raw[t["id"]], domain) for t in trials]
        else:
            data += [describe(r, r, domain) for r in sims]
        joined += data
        for group in ("all", "cold8", *sorted({q["name"] for q in data})):
            sub = [
                q
                for q in data
                if group in ("all", q["name"])
                or (group == "cold8" and q["name"].startswith("new-cold"))
            ]
            for policy in ("guard", "frozen", "candidate"):
                x = [r for r in sub if r["policy"] == policy]
                for lead in (0, 16):
                    table.append(
                        dict(
                            domain=domain,
                            policy=policy,
                            lead=lead,
                            group=group,
                            **stats([q for q in x if q["lead"] == lead]),
                        )
                    )
                if group == "cold8":
                    pairs += compare(
                        [r for r in x if r["lead"]],
                        [r for r in x if not r["lead"]],
                        policy + " early-normal",
                        "cold8",
                        domain,
                    )
            if group == "cold8":
                for lead in (0, 16):
                    for peer in ("frozen", "guard"):
                        a = [r for r in sub if r["policy"] == "candidate" and r["lead"] == lead]
                        b = [r for r in sub if r["policy"] == peer and r["lead"] == lead]
                        pairs += compare(a, b, "candidate-" + peer, f"cold8 lead {lead}", domain)
    for t, g in zip(trials, sims, strict=True):
        a = raw[t["id"]]["frames"]
        b = g["frames"]
        gap = next(
            (j for j, (u, v) in enumerate(zip(a, b, strict=False), 1) if u["cmd"] != v["cmd"]), None
        )
        diff.append(
            dict(
                id=t["id"],
                policy=t["policy"],
                name=t["name"],
                binding=t["binding"],
                lead=t["lead"],
                first_cmd=gap,
                live_slot=t["slot"],
                sim_slot=g["slot"],
                live_near=t["near"],
                sim_near=g["near"],
                **{
                    side + "_" + k: v["summary"][k]
                    for side, v in (("live", t), ("sim", g))
                    for k in ("first", "second", "loss", "post_loss", "switched")
                },
            )
        )
    csvout(folder / "cold-differences.csv", diff)
    csvout(folder / "cold-all.csv", joined)
    csvout(folder / "cold-groups.csv", table)
    csvout(folder / "cold-comparisons.csv", pairs)
    return trials, raw, sims


if __name__ == "__main__":
    simulate(OUT / "results", "cuda")
