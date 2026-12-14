"""Replay all recorded changes of an origin motion inside incoming health events.
Verify both reconstructions and reject deliberately ambiguous traces."""

from basech import *
from copy import deepcopy
from counterhit import for_accounting
from independent import health
from ledger56 import account


def inspect_case(n, i):
    v = runs(n)[i]
    file = batch(n) / v["file"]
    assert sha(file) == v["sha256"]
    result = []
    prior = None
    with gzip.open(file, "rb") as f:
        for line in f:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            if b'"unmatched":2' not in line and b'"nested_receipt":' not in line:
                prior = line
                continue
            frame = json.loads(line)
            s = frame["state"]
            before = json.loads(prior)["state"]
            source = deepcopy(s)
            fixed, j = for_accounting(s)
            assert source == s and j
            independent, impacts, _, _ = health(before, s)
            live = account(before, fixed)
            assert live["unmatched"] == 0 and not live["untied"] and live["residual"] == 0
            assert (live["shield"], live["damage"]) == (independent["shield"], independent["loss"])
            assert live["shield"] + live["damage"] == s["taken"] - before["taken"]
            experiments = 0
            for change in (
                "ambiguous",
                "wrong order",
                "new frame",
                "no hit",
                "wrong owner",
                "value",
                "different shot",
                "wrong tag",
            ):
                a = deepcopy(source)
                start = next(r for r in a["events"] if r["id"] == j["start"])
                end = next(r for r in a["events"] if r["id"] == j["after"])
                if change == "ambiguous":
                    a["events"].insert(a["events"].index(start), start.copy())
                if change == "wrong order":
                    a["events"].remove(start)
                    a["events"].append(start)
                if change == "new frame":
                    start["unity"] += 1
                if change == "no hit":
                    start["clip"] = "Idle"
                if change == "wrong owner":
                    start["src"] = s["playerId"]
                if change == "value":
                    end["amount"] += 1
                if change == "different shot":
                    end["shot"] = 56789
                if change == "wrong tag":
                    end["tag"] = "Unspecified"
                assert not for_accounting(a)[1], change
                try:
                    health(before, a)
                except AssertionError:
                    experiments += 1
                else:
                    raise AssertionError("corrupt identity accepted: " + change)
            assert experiments == 8
            result.append(
                dict(
                    at=s["frame"],
                    accepted=j,
                    old=frame["ledger"],
                    restated=live,
                    independent=independent,
                    negative_checks=experiments,
                )
            )
            prior = line
    return dict(n=n, i=i, raw=v["sha256"], cases=result)


if __name__ == "__main__":
    dest = LOG / "regression" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    data = inspect_case(sys.argv[2], int(sys.argv[3]))
    if not data["cases"]:
        raise ValueError("no applicable events")
    seal(
        dest / "receipt.json",
        data
        | dict(
            files=manifest(
                [BASE / v for v in ("nested_checks.py", "counterhit.py", "independent.py")]
            )
        ),
    )
    print(
        "real frames",
        [(q["at"], q["independent"]) for q in data["cases"]],
        "rejections",
        sum(q["negative_checks"] for q in data["cases"]),
    )
