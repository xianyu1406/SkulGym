"""Matched action-gate intervention. Keep all later choices closed-loop."""

import torch
import numpy as np
from common511 import CFG, OUT, V51, read, rows, write, csvout
from sim511 import banks
from evaluation51 import starts as legacy_bank
from interventions51 import collect
from batch51 import Batch, Priority, gather, high_actor, greedy, alternatives, legal
from teacher51 import pack


@torch.no_grad()
def run(folder, device):
    all_rows = []
    for phase in ("old-primary", "old-pressure", "exam", "timing"):
        if phase.startswith("old-"):
            pressure = phase == "old-pressure"
            bank, order = legacy_bank(device, pressure)
            records = rows(
                V51 / "results" / ("pressure-sim.jsonl.gz" if pressure else "sim.jsonl.gz")
            )
            use = [
                i
                for i, t in enumerate(order)
                if t.get("arm", t["policy"]) == "active" and t["cohort"] in ("blind", "pressure")
            ]
        else:
            bank, order = banks(phase, device)
            records = rows(folder / (phase + "-sim.jsonl.gz"))
            use = [i for i, t in enumerate(order) if t["arm"] == "active" and t["lead"] == 0]
        sub = gather(bank, torch.tensor(use, device=device))
        observation = {i: records[i] for i in use}
        snap, details = collect(sub, list(observation.values()), device)
        # The precise candidate vetoes only dual-alive, noninitial same-key requests.
        filtered = [i for i, d in enumerate(details) if not d["opening"] and d["selected_swap"]]
        meta = [details[i] for i in filtered]
        if not meta:
            continue
        gold = pack(snap, torch.tensor(filtered, device=device))
        n = len(meta) * 2
        runner = Batch(gold["arena"], n, device)
        high = high_actor(V51 / "model/active.pt", device)
        e = runner.env
        e.load(pack(gold, torch.arange(n // 2, device=device).repeat_interleave(2)))
        s0 = e.engine.s.clone()
        traces = []
        keys = []
        totals = torch.zeros((n, 7), device=device, dtype=torch.long)
        snapshots = {}
        for j in range(180):
            choice = runner.ix % 2 == 1 if j == 0 else greedy(high, e.obs, e.age, e.time == 0)
            changed = e.choose(choice)
            key = runner.low(e.obs).argmax(1)
            _, _, _, _, m = runner.step(key)
            log = m["log"]
            keys.append(torch.where(m["elapsed"] > 0, key, -1))
            totals += torch.stack(
                (
                    m["killed"],
                    m["clean"],
                    m["loss"],
                    m["elapsed"],
                    m["miss"],
                    (log[:, :, 6] == 7).sum(1),
                    (log[:, :, 15] + log[:, :, 26]).sum(1),
                ),
                1,
            )
            if j < 4:
                traces.append(log.clone())
                if j in (0, 1, 3):
                    snapshots[(j + 1) * 4] = (
                        totals.clone(),
                        e.engine.s.clone(),
                        e.engine.w.clone(),
                    )
            if j >= 3 and e.done.all():
                break
        log = torch.cat(traces, 1).cpu().numpy().reshape(-1, 2, 16, 39)
        executed = torch.stack(keys, 1).cpu().numpy().reshape(-1, 2, len(keys))
        metrics = totals.cpu().numpy().reshape(-1, 2, 7)
        windows = {
            k: (
                v[0].cpu().numpy().reshape(-1, 2, 7),
                ((v[1][::2] != v[1][1::2]).any(1) | (v[2][::2] != v[2][1::2]).any(1))
                .cpu()
                .tolist(),
            )
            for k, v in snapshots.items()
        }
        for k, d in enumerate(meta):
            parent = observation[d["id"]]
            j = d["tick"]
            actual = parent["frames"][j:]
            assert metrics[k, 1, 3] == len(actual)
            assert metrics[k, 1, 2] == sum(x["loss"] for x in actual)
            assert [a for a in executed[k, 1] if a >= 0] == [
                x["category"] for x in parent["decisions"][j // 4 :]
            ]
            diffs = np.flatnonzero(executed[k, 0] != executed[k, 1])
            contact = np.flatnonzero(
                np.any(log[k, 0, :, [4, 12, 23]] != log[k, 1, :, [4, 12, 23]], axis=0)
            )
            row = dict(
                phase=phase,
                **d,
                cohort=parent["cohort"],
                lead=parent.get("lead", 0),
                first_key_delta=int(diffs[0]) * 4 if diffs.size else None,
                first_hp_delta=int(contact[0]) + 1 if contact.size else None,
                change_type="same"
                if d["keep_key"] == d["swap_key"]
                else "direction"
                if d["keep_key"] // 3 == d["swap_key"] // 3
                else "category",
            )
            for tick, (values, state_diff) in windows.items():
                row[f"state_diff_{tick}"] = state_diff[k]
                for col, arm in enumerate(("keep", "swap")):
                    for v, index in (("loss", 2), ("damage", 6), ("dash", 5), ("elapsed", 3)):
                        row[f"{arm}_{v}_{tick}"] = int(values[k, col, index])
                    if tick == 4:
                        action = log[k, col, 0, 1]
                        onset = log[k, col, :4, 6]
                        row[arm + "_dash_denied"] = bool(
                            6 <= action <= 8 and not (onset == 7).any()
                        )
                        row[arm + "_attack_started"] = bool(((onset == 1) | (onset == 2)).any())
            for col, arm in enumerate(("keep", "swap")):
                row.update(
                    {
                        f"{arm}_{metric}": int(value)
                        for metric, value in zip(
                            "win clean loss frames miss dash dealt".split(),
                            metrics[k, col],
                            strict=True,
                        )
                    }
                )

            def key(m):
                return (-int(m[0]), -int(m[1]), int(m[2]), int(m[3]), int(m[4]))

            a, b = map(key, metrics[k])
            row["preferred"] = "keep" if a < b else "swap" if b < a else "tie"
            row["frame_saving_if_kept"] = row["swap_frames"] - row["keep_frames"]
            all_rows.append(row)
    csvout(folder / "effects.csv", all_rows)
    for name in sorted({r["phase"] for r in all_rows}):
        group = [r for r in all_rows if r["phase"] == name and not r["changed"]]
        print(
            name,
            "same key",
            len(group),
            [sum(t["preferred"] == p for t in group) for p in ("keep", "tie", "swap")],
            flush=True,
        )


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        run(OUT / "results", "cuda")
