from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
from basech import LOG, read, ROOT, CONF
from inspectch import sample
from chapterplan import passed
from chapter import Director
from observe_encounter import Observer
from journey import view
from frozen import source_dependencies


def test_failure_cannot_start_chapter():
    with pytest.raises(RuntimeError, match="stage one did not pass"):
        passed("gate01")


def test_no_practice_policy_in_real_entry():
    state = next(sample("dev02", 20, None))[1]
    with pytest.raises(ValueError, match="practice policy"):
        Director(
            state,
            dict(arm="pathguard", panel="chapter-eval", entry="entry", practice_control="observe"),
        )


def test_calibration_controls_only_use_visible_state():
    variants = ["observe", "spacing", "dodge"]
    checks = 0
    for t, s, d, r in sample("dev02", 20, None):
        if t >= 90:
            break
        if not s["enemyIds"]:
            continue
        for k in variants:
            left = Observer(k)
            right = Observer(k)
            a = left.plan(view(s), t, None)
            b = right.plan(view(s | dict(seed=-1, map="other", route=[], node=0)), t, None)
            assert a == b and a["code"] in (0, 1, 2, 7, 8)
            if k == "observe":
                assert a["code"] == 0
            checks += 1
    assert checks > 12


def test_frozen_loader_covers_control_modules():
    inputs = source_dependencies(ROOT / "calibration/ch1")
    assert set(
        "defensive advance journey chapter grade brain steer instant aerial terrain observe_encounter livech".split()
    ) <= set(inputs)
