from pathlib import Path
import sys

here = str(Path(__file__).resolve().parents[1] / "calibration/v56")
sys.path.insert(0, here)
from reconcile56 import correct

sys.path.remove(here)


def test_entry_probe_is_not_a_risk_decision(tmp_path):
    label = dict(phase="chain", arm="B", id=2, level=2)
    v = dict(
        **label,
        t=31,
        before=0,
        after=2,
        received=1,
        nav="move_probe",
        task="wave",
        intervention="none",
    )
    data = dict(
        intents=[v],
        **{
            k: [dict(**label, interventions=1)]
            for k in ["rooms", "episodes", "overall", "families"]
        },
    )
    correct(data, tmp_path)
    assert not v["risk_change"] and v["probe_change"]
    assert all(
        data[k][0]["interventions"] == 0 for k in ["episodes", "rooms", "overall", "families"]
    )


def test_avoidance_remains_an_intervention(tmp_path):
    tag = dict(phase="safety", arm="C", id=3, level=1)
    v = dict(
        **tag,
        t=55,
        before=2,
        after=7,
        received=1,
        nav="steer_landing",
        task="fight",
        intervention="cross_exposure",
    )
    data = dict(
        intents=[v],
        **{k: [dict(**tag, interventions=1)] for k in ["rooms", "episodes", "overall", "families"]},
    )
    correct(data, tmp_path)
    assert v["risk_change"] and not v["probe_change"]
    assert data["episodes"][0]["interventions"] == 1
