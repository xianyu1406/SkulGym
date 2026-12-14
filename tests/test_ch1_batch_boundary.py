"""Synthetic boundary unit tests only. Never open or write an experiment folder."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "calibration/ch1"))
import independent_chapter as audit


class Memory:
    def __init__(self, routes, n=10, same_seed=False):
        self.plan = [dict(seed=0 if same_seed else i, arm="test_only") for i in range(n)]
        self.lock = dict(
            plan=self.plan,
            kind="chapter-eval",
            files={},
            config={},
            prior_gate="sealed",
            entry="entry",
            first_run="ok",
            skip_story=False,
        )
        self.state = dict(
            version="v1.09.02.3a3",
            build="20492693",
            lock="marker",
            entry="entry",
            matched=True,
            isolated=True,
            removed=True,
            game_exited=True,
            save_unchanged=True,
            trials=[
                dict(
                    id=i,
                    **r,
                    file="unit",
                    sha256=audit.digest(b"unit"),
                    route=routes[i] if i < len(routes) else None,
                    status="second_control" if i < len(routes) else "technical",
                )
                for i, r in enumerate(self.plan)
            ],
        )

    def read(self, p):
        if p.endswith("/session.json"):
            return self.state
        if p.endswith("/unit.json"):
            return self.lock
        raise AssertionError(p)

    def hash(self, path):
        return "marker"

    def raw(self, path):
        return b"unit"


def evaluate(monkeypatch, archive):
    # Isolate only the denominator and route-coverage function. The full
    # raw-frame and allocation checks have separate, real-stream tests.
    monkeypatch.setattr(audit, "registration", lambda *args: None)

    def result(raw, ticket, settings):
        return dict(
            id=ticket["id"],
            seed=ticket["seed"],
            full=True,
            route=ticket["route"],
            kill=True,
            boss=True,
            dead=False,
        )

    monkeypatch.setattr(audit, "unpack", result)
    return audit.inspect(archive, "unit")[0]


@pytest.mark.parametrize(
    "paths,passed",
    [
        ([], False),
        (["a", "b"], False),
        (["a"] * 3, False),
        (["a"] * 10, False),
        (["a", "a", "b"], True),
        (["a", "b", "c", "c"], True),
    ],
)
def test_route_coverage(monkeypatch, paths, passed):
    result = evaluate(monkeypatch, Memory([["start", q, "end"] for q in paths]))
    assert result["total"] == 10 and result["full"] == len(paths)
    assert result["passed"] is passed


@pytest.mark.parametrize("cfg", [{"n": 9}, {"n": 11}, {"same_seed": True}])
def test_cannot_remove_or_duplicate_openings(monkeypatch, cfg):
    with pytest.raises(AssertionError):
        evaluate(monkeypatch, Memory([["a"], ["b"], ["b"]], **cfg))
