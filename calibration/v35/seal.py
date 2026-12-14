"""Immutable transfer bundle and runtime guards. No learning libraries imported."""

import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "reports-v3.5"
CFG = ROOT / "configs/v3.5"
WEIGHTS = DATA / "training/actor.npz"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
        newline="\n",
    )


def verify():
    seal = read(DATA / "freeze.json")
    for name, digest in seal["hashes"].items():
        if sha(ROOT / name) != digest:
            raise ValueError(f"frozen artifact mismatch: {name}")
    return seal


def seal_run():
    if (DATA / "freeze.json").exists() or (DATA / "live").exists():
        raise FileExistsError("transfer already sealed")
    results = read(DATA / "sim-summary.json")
    if results["results"]["fixed"]["success"] == results["results"]["fixed"]["n"]:
        raise RuntimeError("undiscriminating test")
    assert results["parity"]["argmax_disagreement"] == 0
    files = [
        CFG / "protocol.json",
        CFG / "ent.json",
        DATA / "sim.json",
        DATA / "evaluation.json",
        DATA / "sim-summary.json",
        DATA / "training/agent.pt",
        DATA / "training/actor.npz",
        DATA / "training/chosen.json",
        DATA / "training/parameters.json",
        DATA / "training/starts.json",
        ROOT / "calibration/live/transfer.py",
        ROOT / "calibration/live/combat.py",
        ROOT / "calibration/live/capture.py",
        ROOT / "calibration/live/skulgym/spaces.py",
        ROOT / "calibration/live/skulgym/client.py",
        ROOT / "calibration/live/skulgym/env.py",
        ROOT / "calibration/v3/keys.py",
        ROOT / "calibration/v3/policy.py",
        ROOT / "calibration/controls.py",
        *(ROOT / "src/skulgym/first_hit").glob("*.py"),
        *(
            ROOT / "src/skulgym" / x
            for x in ("env.py", "layout.py", "kernels.py", "battle.py", "combat.py", "config.py")
        ),
        *(ROOT / "calibration/v35" / x for x in ("evaluate.py", "train.py", "plan.py", "seal.py")),
    ]
    hashes = {p.relative_to(ROOT).as_posix(): sha(p) for p in files}
    record = dict(
        version="SkulAgent-1.0/first-hit",
        time=datetime.now().astimezone().isoformat(),
        actor=sha(WEIGHTS),
        reference_plugin=sha(ROOT / "calibration/live/bin/SkulGym.dll"),
        hashes=hashes,
    )
    write(DATA / "freeze.json", record)
    print(verify()["time"], record["actor"])


if __name__ == "__main__":
    seal_run()
