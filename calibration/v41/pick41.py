"""Validation ONLY. Rank by hard outcomes before time or action cost."""

from common41 import OUT, read, write, csvout
from batch41 import rank
from learn41 import SEEDS, VARIANTS


def choose(folder=OUT):
    table = []
    records = []
    for variant in VARIANTS:
        for seed in SEEDS:
            name = f"{variant}-{seed}"
            f = OUT / "train" / name
            s = read(f / "summary.json")
            rows = [
                __import__("json").loads(r) for r in (f / "train.jsonl").read_text().splitlines()
            ]
            top = max((x for x in rows if "validation" in x), key=lambda x: rank(x["validation"]))
            assert top["update"] == s["update"] and s["validation"] == top["validation"]
            table.append(
                dict(
                    run=name, **{k: v for k, v in s.items() if k != "validation"}, **s["validation"]
                )
            )
            records += [
                dict(
                    run=name,
                    **{k: v for k, v in x.items() if k != "validation"},
                    **{"val_" + k: v for k, v in x.get("validation", {}).items()},
                )
                for x in rows
            ]
    winner = max(table, key=rank)
    results = dict(
        selected=winner["run"],
        winner=winner,
        all=table,
        criteria="lexicographic clean,kill,-harm,exact initial response on late uncooled starts,-cost. First checkpoint breaks ties.",
    )
    write(folder / "selection.json", results)
    csvout(folder / "validation.csv", table)
    csvout(folder / "training.csv", records)
    print(winner, flush=True)
    return results


if __name__ == "__main__":
    if (OUT / "freeze.json").exists():
        raise FileExistsError("already evaluated")
    choose()
