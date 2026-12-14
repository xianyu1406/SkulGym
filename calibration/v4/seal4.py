"""One-way freeze of the second generation, observable contract, actor order, and adjudication."""

import datetime
import hashlib
import json
import random
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports-v4"
CFG = ROOT / "configs/v4"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def write(p, x):
    p.write_text(json.dumps(x, indent=2, ensure_ascii=False), encoding="utf8", newline="\n")


def verify():
    manifest = read(OUT / "freeze.json")
    for k, h in manifest["hashes"].items():
        if sha(ROOT / k) != h:
            raise ValueError("changed artifact " + k)
    return manifest


def seal():
    if (OUT / "freeze.json").exists() or (OUT / "live").exists():
        raise FileExistsError("test already opened")
    for path, h in read(OUT / "engine-lock.json")["hashes"].items():
        assert sha(ROOT / path) == h
    winner = max(read(OUT / "selection.json"), key=lambda r: r["score"])
    source = OUT / winner["model"]
    dest = OUT / "model"
    dest.mkdir(exist_ok=True)
    for name in ["agent.pt", "actor.npz", "settings.json", "summary.json"]:
        shutil.copy2(source / name, dest / name)
    exams = read(CFG / "exams.json")
    rng = random.Random(exams["order_seed"])
    order = []
    for rep in range(exams["replicas"]):
        group = [
            dict(
                name=x["name"],
                start=x,
                exam=x["exam"],
                rep=rep + 1,
                policy=policy,
                repeat=winner["repeat"],
                limit=exams["duration"],
            )
            for x in exams["blind"]
            for policy in exams["policies"]
        ]
        rng.shuffle(group)
        order += group
    write(OUT / "order.json", [q | {"id": j} for j, q in enumerate(order)])
    files = [
        *dest.glob("*"),
        OUT / "order.json",
        OUT / "engine-lock.json",
        OUT / "selection.json",
        CFG / "exams.json",
        CFG / "controls.json",
        CFG / "physics.json",
        ROOT / "configs/v3/ent.json",
        ROOT / "reports-v3.5/training/actor.npz",
        *(ROOT / "src/skulgym/duel").glob("*.py"),
        *(
            ROOT / "src/skulgym" / name
            for name in (
                "config.py",
                "kernels.py",
                "layout.py",
                "battle.py",
                "first_hit/interface.py",
            )
        ),
        *(
            ROOT / "calibration/v4" / f
            for f in ("design.py", "train.py", "seal4.py", "judge.py", "evaluate.py", "analyze.py")
        ),
        ROOT / "calibration/v4live/run_duel.py",
        ROOT / "calibration/v4live/transfer.py",
        ROOT / "calibration/v3/keys.py",
        ROOT / "duel-native/src/lib.rs",
        *(ROOT / "calibration/v4live/bridge").glob("*.cs"),
    ]
    body = dict(
        version="SkulAgent-2",
        selected=winner["model"],
        repeat=winner["repeat"],
        locked=datetime.datetime.now().astimezone().isoformat(),
        hashes={f.relative_to(ROOT).as_posix(): sha(f) for f in files},
        actor=sha(dest / "actor.npz"),
        plugin=sha(ROOT / "calibration/v4live/bin/SkulGym.dll"),
    )
    write(OUT / "freeze.json", body)
    print(verify()["locked"], len(order), body["actor"])


if __name__ == "__main__":
    seal()
