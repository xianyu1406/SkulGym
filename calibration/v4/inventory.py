"""Catalog retained training artifacts and verify all exports against saved parameters."""

import csv
import json

import numpy as np
import torch
from design import OUT
from seal4 import read, sha, verify

TRAINING = ("smoke4", "ppo2", "ppo4", "response4", "target4", "resume-test", "resume-exact")


def inventory(out):
    spec = verify()
    entries = []
    for name in TRAINING:
        folder = OUT / name
        updates = [
            json.loads(r) for r in (folder / "train.jsonl").read_text(encoding="utf8").splitlines()
        ]
        ckpts = {int(p.stem.split("-")[-1]): p for p in (folder / "checkpoints").glob("*.pt")}
        assert {r["update"] for r in updates if "validation" in r} == ckpts.keys()
        assert all(np.isfinite(r["loss"]) for r in updates)
        best = read(folder / "summary.json")["chosen"]
        net = torch.load(folder / "agent.pt", map_location="cpu", weights_only=True)
        assert net["update"] == best
        saved = torch.load(ckpts[best], map_location="cpu", weights_only=True)
        assert all(torch.equal(v, saved["net"][k]) for k, v in net["net"].items())
        with np.load(folder / "actor.npz", allow_pickle=False) as actor:
            for j, k in enumerate((0, 2, 4)):
                for key, part in (("w", "weight"), ("b", "bias")):
                    assert np.array_equal(
                        actor[f"{key}{j}"], net["net"][f"actor.{k}.{part}"].numpy()
                    )
        for step, p in sorted(ckpts.items()):
            entries.append(
                dict(
                    run=name,
                    update=step,
                    retained_best=best == step,
                    used_for_live=best == step and name == spec["selected"],
                    file=p.relative_to(OUT).as_posix(),
                    bytes=p.stat().st_size,
                    sha256=sha(p),
                )
            )
    assert sha(OUT / spec["selected"] / "actor.npz") == spec["actor"]
    with (out / "checkpoints.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(entries[0]))
        writer.writeheader()
        writer.writerows(entries)
    print(len(entries), "checkpoints, all selected tensors match")
    return entries


if __name__ == "__main__":
    inventory(OUT / "results")
