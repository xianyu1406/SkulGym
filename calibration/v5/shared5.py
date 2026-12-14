"""Versioned data contracts with no dependency on GPU or game modules."""

from pathlib import Path
import datetime, sys, csv, json, gzip, hashlib

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "configs/v5"
OUT = ROOT / "reports-v5"
V41 = ROOT / "reports-v4.1"
C41 = ROOT / "configs/v4.1"
for d in (ROOT, ROOT / "calibration/v41", ROOT / "calibration/v4", ROOT / "src/skulgym/duel"):
    sys.path.append(str(d))
from common41 import sha, write, read, rows, keyhash, csvout
from online41 import History, decide
from signals import CODES, expand, rule, inference
import numpy as np


def now():
    return datetime.datetime.now().astimezone().isoformat()


def csvread(file):
    with open(file, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def manifest(paths):
    return {f.relative_to(ROOT).as_posix(): sha(f) for f in paths}


def validate(d):
    for path, expected in d.items():
        if sha(ROOT / path) != expected:
            raise ValueError("hash mismatch " + path)


def verify(stage):
    contract = read(OUT / f"{stage}-lock.json")
    validate(contract["files"])
    validate(read(V41 / "freeze.json")["hashes"])
    return contract


def actors(candidate=False):
    out = {}
    for name, path in [("frozen", V41 / "model/actor.npz")] + (
        [("candidate", OUT / "model/actor.npz")] if candidate else []
    ):
        with np.load(path, allow_pickle=False) as z:
            out[name] = dict(z)
        for a in out[name].values():
            a.flags.writeable = False
    return out


def act(name, x, weights):
    if name == "guard":
        return rule(x), []
    inp = x.copy()
    if name == "frozen":
        inp[72:] = 0
    values = inference(weights[name], inp)
    return CODES[int(values.argmax())], values.tolist()


def switch_history(x):
    return np.concatenate((x[:12], x[24:36], x[12:24]))
