"""Version boundaries: all V5.5 records are read-only."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "v55"))
from common55 import *
from common55 import OUT as V55, CFG as C55, trials as old_trials

OUT = ROOT / "reports-v5.6"
CFG = ROOT / "configs/v5.6"
PKG = ROOT / "calibration/v56"


def trials(phase):
    data = read(OUT / phase / "session.json")
    check(data)
    return data["trials"]


def surface(s):
    ray = s["rays"][12]
    return s["footY"] + 0.5 * s["bodyHeight"] - ray if 0 < ray < 16 else None


def typed(v):
    return json.dumps(
        v, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=lambda x: x.item()
    )
