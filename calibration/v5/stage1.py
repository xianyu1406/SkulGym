"""Record the evidence for a training run before the challenger sees any test outcomes."""

from shared5 import OUT, read, write, now, sha
from tables5 import load_stage, tabulate


def assess_first():
    folder = OUT / "results"
    data, _ = load_stage("first", folder, "cpu")
    summary = tabulate(folder, data)
    first = summary["live/first/frozen/all"]
    old = summary["live/legacy/normal/cold8"]
    early = summary["live/legacy/early/cold8"]
    evidence = read(OUT / "teacher/stats.json")
    print(
        "frozen",
        first,
        "long cooldown",
        [old["clean"], early["clean"], old["loss"], early["loss"]],
        flush=True,
    )
    if (first["loss"] or old["loss"]) and evidence["corrected"] and evidence["preventive"]:
        write(
            OUT / "training-decision.json",
            dict(
                time=now(),
                first=first,
                normal=old,
                early=early,
                hash=sha(OUT / "first/session.json"),
                teacher=evidence,
                eligible=True,
                rationale="Live end-to-end damage + stable simulator corrections. Keep original model and test a small imitation/PPO update.",
                budget="2 seeds x 2 feature settings x 36 updates x 48 ticks x 1024 rows; four physical ticks per decision.",
                priority=["dual", "clean", "-loss", "-post_first_loss", "cold_clean", "-cost"],
            ),
        )
    else:
        raise RuntimeError("No demonstrated need for training")


if __name__ == "__main__":
    assess_first()
