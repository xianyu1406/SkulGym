"""Confirmation set. Created after inspecting the first split. No fitting."""

import hashlib
import json
from pathlib import Path

from controls import expand


def sequences():
    controls = {
        "left_turn_tap": [1] * 8 + [5] + [0] * 11 + [3],
        "counterjump": [2] * 8 + [4] + [1] * 7 + [2] * 8 + [0] * 8 + [3],
        "dash_jump_8": [8] + [0] * 7 + [3],
        "dash_jump_16": [6] + [0] * 15 + [3],
        "jump_20_air": [2] * 8 + [5] + [2] * 19 + [5] + [2] * 15 + [8] + [0] * 3 + [2] * 32,
        "coast_away": [1] * 20 + [7] + [0] * 3 + [2] * 40,
        "recast_19": [6] + [0] * 18 + [6],
        "recast_28": [6] + [0] * 27 + [6],
        "recast_72": [6] + [0] * 71 + [6],
        "idle_air_dash": [3] + [0] * 11 + [3] + [0] * 19 + [6],
    }
    items = []
    for name, a in controls.items():
        seq = [0] * 4 + a + [0] * (124 - len(a))
        items.append(
            dict(
                name=name,
                split="blind",
                keys=seq,
                repeat4=[key for x in seq[::4] for key in expand(x, 4)] == seq,
            )
        )
    return [e | {"rep": r} for r in (1, 2, 3) for e in items]


if __name__ == "__main__":
    data = json.dumps(sequences(), separators=(",", ":")).encode()
    Path(__file__).with_suffix(".json").write_bytes(data)
    print(hashlib.sha256(data).hexdigest())
