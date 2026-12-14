"""Rebuild the frozen V2 source tree under a temporary root; never skip its own hash checks."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["verify", "reproduce", "view", "bench"], default="verify")
    p.add_argument("--out", type=Path, default=ROOT / "reports-v3/legacy-v2")
    p.add_argument("--index", type=int, default=57)
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    args = p.parse_args()
    manifest = json.loads((ROOT / "reports-v3/v2-manifest.json").read_text())
    with tempfile.TemporaryDirectory(prefix="skulgym-original-") as d:
        base = Path(d).resolve()
        with zipfile.ZipFile(ROOT / "reports-v3/v2.zip") as z:
            for path, checksum in manifest.items():
                target = (base / path).resolve()
                if not target.is_relative_to(base):
                    raise ValueError(path)
                data = z.read("SkulGym/" + path)
                if hashlib.sha256(data).hexdigest() != checksum:
                    raise ValueError(path)
                target.parent.mkdir(exist_ok=True, parents=True)
                target.write_bytes(data)
        env = dict(os.environ, PYTHONPATH=str(base / "src"))
        if args.mode == "reproduce" and args.device == "cuda":
            cargo_root = ROOT.parents[1] / "work"
            if (cargo_root / "cargo/bin/cargo.exe").exists():
                env.update(
                    CARGO_HOME=str(cargo_root / "cargo"), RUSTUP_HOME=str(cargo_root / "rustup")
                )
                env["PATH"] = str(cargo_root / "cargo/bin") + os.pathsep + env["PATH"]
            subprocess.run(
                ["cargo", "build", "--release", "--locked", "--manifest-path", "native/Cargo.toml"],
                env=env,
                cwd=base,
                check=True,
            )
        out = args.out.resolve()
        commands = {
            "verify": [
                "-c",
                "from skulgym.replay import Tape; Tape.load('reports-v2/movement.npz').verify();print('Original V2 tape matches.')",
            ],
            "view": [
                "-m",
                "skulgym.viewer",
                "--replay",
                "reports-v2/movement.npz",
                "--device",
                "cpu",
                "--index",
                str(args.index),
            ],
            "reproduce": ["calibration/reproduce.py", "--out", str(out), "--device", args.device],
            "bench": [
                str(ROOT / "calibration/v3/bench.py"),
                "--version",
                "2",
                "--output",
                str(out),
            ],
        }
        subprocess.run([sys.executable, *commands[args.mode]], env=env, cwd=base, check=True)


if __name__ == "__main__":
    main()
