"""Resume an unmodified V4 run, keeping the serialized generator state on the host."""

import argparse
import json
from pathlib import Path

import torch
import train

from skulgym.duel.env import Duel


class RestoredDuel(Duel):
    def load(self, snapshot):
        # torch.load(map_location="cuda") also moves the host ByteTensor used by
        # Generator.set_state. Physical state and the entire rollout stay on CUDA.
        return super().load(dict(snapshot, rng=snapshot["rng"].cpu()))


def resume(checkpoint: Path, out: Path, updates: int | None):
    source = checkpoint.resolve().parents[1]
    args = json.loads((source / "settings.json").read_text(encoding="utf8"))["args"]
    if out.exists():
        raise FileExistsError(out)
    data = torch.load(checkpoint, weights_only=True, map_location="cpu")
    end = updates if updates is not None else args["updates"]
    if end <= data["update"]:
        raise ValueError("Choose an end update strictly after the checkpoint")
    args.setdefault("target", False)
    args.setdefault("response", False)
    args.update(out=out, updates=end, resume=checkpoint, warm=None)
    # Bind the post-freeze compatibility adapter only inside this training process.
    previous = train.Duel
    try:
        train.Duel = RestoredDuel
        with torch.cuda.stream(torch.cuda.Stream()):
            train.run(argparse.Namespace(**args))
    finally:
        train.Duel = previous


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--updates", type=int, help="Final update number. Defaults to the original schedule."
    )
    args = parser.parse_args()
    resume(args.checkpoint, args.out, args.updates)
