"""V5.5 owns new output only. Reuse old contracts without changing a sealed file."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "v54"))
from common54 import *
from common54 import OUT as V54, CFG as C54
from controls54 import expand54

OUT = ROOT / "reports-v5.5"
CFG = ROOT / "configs/v5.5"
PKG = ROOT / "calibration/v55"


def trials(group):
    db = read(OUT / group / "session.json")
    check(db)
    return db["trials"]


def natural(s):
    return bool(
        s["map"]
        and s["room"] >= 1
        and s["chapter"] == "Chapter1"
        and not s["blocked"]
        and s["dt"] > 0
        and s["hp"] > 0
    )


def initial(s):
    if not (
        natural(s)
        and s["skull"] == "Skul"
        and s["difficulty"] == -1
        and not s["rookie"]
        and not s["items"]
        and len(s["traits"]) == 12
        and not any(s["traits"])
        and s["hp"] == 100
        and not s["taken"]
        and not s["damage"]
    ):
        raise ValueError("not a natural clean start")


def obj(s):
    for i, n in enumerate(s["objectNames"]):
        dx, dy, inter, active, popup, gate = s["objects"][6 * i : 6 * i + 6]
        yield dict(
            name=n,
            category=n.split("/")[0],
            dx=dx,
            dy=dy,
            x=s["x"] + dx,
            y=s["y"] + dy,
            active=bool(active),
            interactive=bool(inter),
            popup=bool(popup),
            gate=bool(gate),
            kind="gate",
        )


def atomic(p, m):
    q = p.with_suffix(".partial")
    write(q, m)
    q.replace(p)
