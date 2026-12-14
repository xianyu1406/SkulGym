"""Pre-register group labels BEFORE collecting a frame. Repetitions never cross sets."""

import hashlib
import json
from pathlib import Path

from controls import expand


def design():
    specs = []

    def case(name, keys, split="fit", length=100):
        seq = [0] * 4 + keys
        if len(seq) > length:
            raise ValueError(name)
        seq += [0] * (length - len(seq))
        assert len(seq) % 4 == 0
        q4 = seq[::4]
        exact = [key for a in q4 for key in expand(a, 4)] == seq
        specs.append(dict(name=name, split=split, keys=seq, repeat4=exact))

    def pair(a, k, b):
        return [a] + [0] * (k - 1) + [b]

    case("idle", [])
    case("right_stop", [2] * 32)
    case("left_stop", [1] * 24)
    case("reverse", [2] * 20 + [1] * 32)
    case("jump_tap", [3])
    case("jump_hold", [3] * 40)
    case("jump_left", [4] + [1] * 19)
    case("jump_right", [5] + [2] * 27)
    for k in (2, 8, 16, 21, 32):
        case(f"jump_pair_{k}", pair(3, k, 3))
    case("jump_release", [3] * 6 + [0] * 4 + [3] * 3)
    case("dash_neutral", [6])
    case("dash_left", [7])
    case("dash_right", [8])
    case("dash_faced_left", [1] * 8 + [7])
    case("dash_hold", [8] * 40)
    case("dash_resume", [8] + [2] * 43)
    case("dash_resume_back", [8] + [1] * 40)
    for k in (2, 4, 8, 16, 23, 24, 25, 40, 64, 65, 66, 67):
        case(f"dash_pair_{k}", pair(6, k, 6), length=112)
    case("third_early", pair(6, 8, 6) + [0] * 25 + [6])
    case("third_ready", pair(6, 8, 6) + [0] * 41 + [6])
    for k in (8, 20, 32):
        case(f"air_{k}", pair(3, k, 6))
    case("jump_out", pair(6, 12, 3))
    case("turn_dash", [1] * 12 + [8])

    # Held out as entire key sequences, including new trigger intervals and transitions.
    def test(name, keys, length=112):
        case(name, keys, "holdout", length)

    test("zigzag", [1] * 12 + [2] * 36 + [0] * 8 + [1] * 8)
    test("long_jump", [3] * 28)
    test("late_jump", pair(3, 28, 3))
    test("fast_jump", pair(3, 5, 3))
    test("running_jump", [2] * 12 + [5] + [2] * 39 + [1] * 16)
    test("turn_jump", [1] * 16 + [5] + [2] * 11 + [4] + [1] * 27)
    test("dash_after_left", [1] * 16 + [6])
    test("dash_then_run", [6] + [0] * 3 + [2] * 36)
    test("dash_then_reverse", [2] * 12 + [8] + [0] * 3 + [1] * 32)
    for k in (3, 11, 20, 26, 48, 63, 68):
        test(f"recast_{k}", pair(6, k, 6))
    test("air_drop", pair(3, 27, 6))
    test(
        "air_chain",
        [2] * 12 + [5] + [2] * 15 + [5] + [2] * 11 + [8] + [0] * 3 + [2] * 36,
        length=128,
    )
    test("left_chain", [1] * 8 + [4] + [1] * 11 + [4] + [1] * 15 + [7] + [0] * 3 + [1] * 20)
    test("air_recast", pair(3, 16, 6) + [0] * 7 + [6])
    test("triple_dash", pair(6, 12, 6) + [0] * 31 + [6])
    assert len({tuple(x["keys"]) + tuple([0] * (128 - len(x["keys"]))) for x in specs}) == len(
        specs
    )
    # Interleave repetitions so a short transient cannot affect all three replicas.
    return [c | {"rep": rep + 1} for rep in range(3) for c in specs]


if __name__ == "__main__":
    path = Path(__file__).with_name("plan.json")
    data = design()
    encoded = json.dumps(data, separators=(",", ":")).encode()
    path.write_bytes(encoded)
    print(len(data), hashlib.sha256(encoded).hexdigest())
