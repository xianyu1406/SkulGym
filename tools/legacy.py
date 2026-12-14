"""Restore the unmodified v0.1.0 package in a temporary import root and run it."""

import argparse
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports-v2"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tape", type=Path, default=ROOT / "reports/demo.npz")
    p.add_argument("--batch", type=Path, help="optional calibration batch from compare.py")
    p.add_argument("--output", type=Path)
    p.add_argument("--view", action="store_true")
    p.add_argument("--bench", type=Path)
    p.add_argument("--index", type=int, default=0)
    args = p.parse_args()
    manifest = json.loads((BASE / "v1-sha256.json").read_text())
    with tempfile.TemporaryDirectory(prefix="sg-v1-") as temp:
        with zipfile.ZipFile(BASE / "v1-source.zip") as z:
            for rel, expected in manifest.items():
                if not rel.startswith("src/skulgym/"):
                    continue
                b = z.read("SkulGym/" + rel)
                if hashlib.sha256(b).hexdigest() != expected:
                    raise ValueError("modified V1 source")
                out = Path(temp) / rel
                assert out.resolve().is_relative_to(Path(temp).resolve())
                out.parent.mkdir(exist_ok=True, parents=True)
                out.write_bytes(b)
        sys.path.insert(0, str(Path(temp) / "src"))
        import skulgym
        from skulgym.replay import Tape

        assert Path(skulgym.__file__).is_relative_to(Path(temp))
        print("Verified V1 package", skulgym.__file__)
        if args.bench:
            from skulgym.bench import main as run_bench

            sys.argv = [
                "skulgym-bench",
                "--sizes",
                "4096",
                "--modes",
                "cuda",
                "legal",
                "--trials",
                "3",
                "--seconds",
                "0.8",
                "--out",
                str(args.bench),
            ]
            run_bench()
        elif args.batch:
            import numpy as np
            import torch

            from skulgym import Rules, SkulGym
            from skulgym import layout as L

            keys = torch.from_numpy(np.load(args.batch, allow_pickle=False))
            # No interference is possible before the last frame of this benchmark.
            c = Rules(
                repeat=1,
                width=30000,
                spawn_x=12000,
                boss_spawn_x=24000,
                spawn_jitter=0,
                chase_ticks=30000,
                boss_speed=0,
                ledge1_y=0,
                ledge2_y=0,
            )
            assert len(keys) < c.chase_ticks
            e = SkulGym(keys.shape[1], "cpu", config=c, reuse_buffers=True)
            states = [e.state.clone()]
            for a in keys:
                e.step(a)
                states.append(e.state.clone())
            np.save(
                args.output,
                torch.stack(states)[
                    :, :, [L.X, L.Y, L.FACE, L.GROUND, L.JUMPS, L.DASH, L.DCD, L.T]
                ].numpy(),
            )
        elif args.view:
            from skulgym.viewer import main as viewer

            sys.argv = [
                "skulgym",
                "--device",
                "cpu",
                "--replay",
                str(args.tape),
                "--index",
                str(args.index),
            ]
            viewer()
        else:
            Tape.load(args.tape).verify()
            print("V1 replay verified with original fingerprint")


if __name__ == "__main__":
    main()
