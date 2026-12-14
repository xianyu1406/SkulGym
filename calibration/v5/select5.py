"""Validation and origin checks. Final openings are never scored in model selection."""

import json, shutil
from pathlib import Path
import torch
import numpy as np
from shared5 import OUT, ROOT, CFG, V41, read, write, sha, csvout, now
from learn5 import SEEDS, rank, evaluate, validation_bank
from search5 import Batch, load_actor


def selection(folder, device, commit=False):
    if commit and (OUT / "model").exists():
        raise FileExistsError("already selected")
    scores = []
    log = []
    idx = []
    val = Batch(validation_bank(device), device=device)
    prior = evaluate(load_actor(device=device), val, False)
    assert prior == read(OUT / "train/baseline.json")
    for seed in SEEDS:
        for prefix in ("base72", "public80"):
            name = f"{prefix}-{seed}"
            directory = OUT / "train" / name
            settings = read(directory / "settings.json")
            summary = read(directory / "summary.json")
            data = [
                json.loads(line) for line in (directory / "train.jsonl").read_text().splitlines()
            ]
            assert len(data) == settings["updates"]
            assert sha(OUT / "teacher/examples.npz") == settings["examples"]
            candidates = [r for r in data if "validation" in r]
            best = max(candidates, key=lambda r: rank(r["validation"]))
            assert best["update"] == summary["update"]
            for r in candidates:
                f = directory / "checkpoints" / f"update-{r['update']:04d}.pt"
                idx.append(
                    dict(
                        run=name,
                        update=r["update"],
                        file=f.relative_to(OUT).as_posix(),
                        sha256=sha(f),
                        selected_in_run=r is best,
                    )
                )
            path = directory / "agent.pt"
            net = load_actor(path, device)
            test = evaluate(net, val, settings["extra"])
            assert test == best["validation"] == summary["validation"], (
                name,
                test,
                best["validation"],
            )
            snap = torch.load(
                directory / "checkpoints" / f"update-{best['update']:04d}.pt",
                map_location="cpu",
                weights_only=True,
            )
            assert all(torch.equal(w.cpu(), snap["net"][k]) for k, w in net.state_dict().items())
            with np.load(directory / "actor.npz", allow_pickle=False) as z:
                for j, k in enumerate((0, 2, 4)):
                    for s, param in (("w", "weight"), ("b", "bias")):
                        assert np.array_equal(
                            z[s + str(j)], getattr(net.actor[k], param).detach().cpu().numpy()
                        )
                if not settings["extra"]:
                    assert not z["w0"][:, 72:].any()
            for row in data:
                log.append(
                    dict(
                        run=name,
                        **{k: v for k, v in row.items() if k != "validation"},
                        **{"val_" + k: v for k, v in row.get("validation", {}).items()},
                    )
                )
            scores.append(
                dict(run=name, **{k: v for k, v in summary.items() if k != "validation"}, **test)
            )
    winner = max(scores, key=rank)
    print("V4.1", prior, "winner", winner, flush=True)
    csvout(folder / "training.csv", log)
    csvout(folder / "checkpoints.csv", idx)
    csvout(folder / "validation.csv", scores)
    result = dict(
        baseline=prior,
        winner=winner,
        all=scores,
        ranking="dual kills, clean, low cumulative harm, low post-first harm, cold-start clean, low action/time cost; lexicographic",
    )
    if commit:
        dest = OUT / "model"
        dest.mkdir()
        for p in ("actor.npz", "agent.pt", "settings.json", "summary.json"):
            shutil.copyfile(OUT / "train" / winner["run"] / p, dest / p)
        write(OUT / "selection.json", result)
    else:
        assert result == read(OUT / "selection.json")
    return result


def demonstrate(folder, device="cpu"):
    with np.load(OUT / "teacher/examples.npz", allow_pickle=False) as z:
        bank = tuple(torch.tensor(z[k], device=device) for k in ("s", "w", "priority"))
        runner = Batch(bank, device=device, horizon=736)
        runner.env.limits.copy_(torch.tensor(z["limits"], device=device))
        locked = load_actor(device=device)
        result = runner.play(locked, edit=torch.tensor(z["labels"], device=device).T, examples=True)
        np.testing.assert_allclose(result["x"].cpu().numpy(), z["obs"], atol=0.00001)
        assert np.array_equal(result["t"].cpu().numpy(), z["outcomes"])
        assert result["t"][:, 0].all()
        late = z["limits"][::3] == 736
        stats = []
        for model in ("frozen", "candidate"):
            net = locked if model == "frozen" else load_actor(OUT / "model/agent.pt", device)
            m = runner.play(net, model == "candidate")
            c = m["t"].cpu().numpy().reshape(-1, 3, 11)
            for label, group in (("original", ~late), ("moved", late)):
                t = c[group]
                stats.append(
                    dict(
                        policy=model,
                        group=label,
                        n=len(t),
                        clean=int(t[:, 0, 0].sum()),
                        stable_all=int(t[:, :, 0].all(1).sum()),
                        harm=int(t[:, 0, 2].sum()),
                        miss=int(t[:, 0, 3].sum()),
                        median=float(np.median(t[:, 0, 4])),
                    )
                )
        csvout(folder / "teaching.csv", stats)
        return stats


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        selection(OUT / "results", "cuda", True)
        print(demonstrate(OUT / "results", "cuda"))
