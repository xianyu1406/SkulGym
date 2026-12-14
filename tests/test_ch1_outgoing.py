"""Keep legacy receipts, verify unambiguous player attribution across nested effects."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from independent_chapter import outgoing
from outledger import adjusted
from basech import LOG, read


def event(kind, hp, amount=0, move=1, dst=2, src=1):
    return dict(kind=kind, hp=hp, amount=amount, move=move, dst=dst, src=src, shot=0)


def resolve(xs):
    return adjusted(dict(playerId=1), dict(events=xs))


@pytest.mark.parametrize("effect", [1, 2])
def test_landing_effects_resolve_last_in_first_out(effect):
    lines = [
        event("prehp", 947),
        event("prehp", 912, move=effect),
        event("health", 892, 20, effect),
        event("health", 892, 35),
        event("prehp", 892, move=effect),
        event("health", 888, 4, effect),
    ]
    q, dead, issues = resolve(lines)
    assert not issues and [h[1] for h in q] == [20, 35, 4]
    assert sum(h[1] for h in q) == 59
    if effect == 2:
        old, _ = outgoing(dict(playerId=1), dict(events=lines))
        assert sum(h[1] for h in old) == 79


def test_separate_owner_cannot_receive_credit():
    q, dead, w = resolve(
        [
            event("prehp", 55),
            event("prehp", 35, src=4),
            event("health", 15, 20, src=4),
            event("health", 15, 20),
        ]
    )
    assert not w and q == [(2, 20.0, 35)]


def test_lethal_and_parallel_targets():
    q, dead, w = resolve(
        [
            event("prehp", 4),
            event("prehp", 7, dst=8),
            event("health", 1, 6, dst=8),
            event("health", 0, 9),
            dict(kind="death", dead=True, src=2),
        ]
    )
    assert not w and q == [(8, 6.0, 1), (2, 4.0, 0)] and dead == {2}


def test_missing_start_has_no_credit():
    q, dead, w = resolve([event("health", 0, 5)])
    assert not q and w == [(2, 0, "unmatched")]


def test_first_cohort_fixed_output_not_a_new_attempt():
    adjusted_rows = read(LOG / "outgoing/final01/corrections.json")
    assert len(adjusted_rows) == 10 and sum(z["full"] for z in adjusted_rows) == 1
    assert not any(r["issues"] for r in adjusted_rows)
    assert sum(len(z["changes"]) for z in adjusted_rows) == 54
    q = adjusted_rows[6]
    assert q["boss"] == 2159.0 and q["old_boss"] == 2483.0
    assert q["phase"] == q["observed"] == {"0": 1079.0, "1": 1080.0}
    assert sum(x["excess"] for x in q["changes"]) == 953.0
