"""Read the complete, exact grid. Distinguish tie choices from forced changes."""

from pathlib import Path
from collections import Counter
from fractions import Fraction as F
import csv, json


def read_csv(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def audit(d):
    z = json.loads((d / "exact_results.json").read_bytes())
    a = read_csv(d / "allocation_first_tie.csv")
    b = read_csv(d / "allocation_last_tie.csv")
    assert len(a) == len(b) == 1875
    common = Counter()
    for x, y in zip(a, b, strict=True):
        p, q, e, f, r = (
            F(x[k]) for k in ("stage1", "stage2", "eff1", "eff2", "historical_guard")
        )
        assert F(x["expected_label_1"]) == p * (1 - e * r)
        assert F(x["early"]) == (1 - p + p * e) * (1 - q)
        assert F(x["late"]) == (1 - p) * (1 - q + q * f)
        assert F(x["loss_gap"]) == -((p * e * r) ** 2) / (2 - p * (1 - e * r))
        if p != q and p * (1 - e * r) != q:
            assert x == y
            if F(x["loss_gap"]) < 0:
                common[
                    "worse"
                    if F(x["gap"]) < 0
                    else "better"
                    if F(x["gap"]) > 0
                    else "tied"
                ] += 1
    q = read_csv(d / "resource_choices.csv")
    assert len(q) == 768

    def opt(v):
        return {
            k for k, s in json.loads(v["values"]).items() if F(s) == F(v["success"])
        }

    forced = []
    diff = Counter()
    for x, y in zip(q[::2], q[1::2], strict=True):
        assert all(
            x[k] == y[k] for k in ("credits", "owned", "steps", "supported", "passed")
        )
        if x["passed"] == "True" or F(x["success"]) == 0 or F(y["success"]) == 0:
            continue
        diff["both_feasible"] += 1
        diff["different"] += int(x["action"] != y["action"])
        if opt(x).isdisjoint(opt(y)):
            forced.append((x, y))
    assert len(forced) == 8 and diff["both_feasible"] == 130 and diff["different"] == 12
    assert sum(common.values()) == 800
    results = dict(
        no_score_ties=dict(common), forced_optimal_change=len(forced), examples=forced
    )
    file = d / "平局敏感性.json"
    body = json.dumps(results, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if not file.exists():
        file.write_bytes(body.encode())
    assert file.read_bytes() == body.encode()
    print(
        "PASS exact formulas, no-tie cases",
        dict(common),
        "forced resource changes",
        len(forced),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O")
    audit(Path(__file__).resolve().parent)
