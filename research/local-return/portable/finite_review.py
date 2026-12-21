"""Build exact, finite checks. These are parameter settings, not trials."""

from decision_fixtures import *
from pathlib import Path
import io, csv, json, sys, hashlib
from collections import Counter


def representation(x):
    if isinstance(x, F):
        return str(x)
    raise TypeError(type(x).__name__)


def rows_csv(rows):
    f = io.StringIO(newline="")
    out = csv.DictWriter(f, fieldnames=list(rows[0]))
    out.writeheader()
    out.writerows(rows)
    return f.getvalue()


def write(p, body):
    if not p.exists():
        p.write_bytes(body.encode("utf-8"))
    if p.read_bytes() != body.encode("utf-8"):
        raise ValueError("previous output differs " + p.name)


def run(d):
    registration = d / "finite_control_checks.json"
    assert (
        hashlib.sha256(registration.read_bytes()).hexdigest()
        == "43efc03395cddf89be052f04b2bcf69d75beb00f4c5a272a2b8b1f392d4dc939"
    )
    result = {}
    for early, label in ((True, "first_tie"), (False, "last_tie")):
        items = list(grid(early))
        count = Counter()
        examples = {}
        assert len(items) == 1875
        for x in items:
            assert x["label_brier"] <= x["untreated_brier"]
            k = "worse" if x["gap"] < 0 else "better" if x["gap"] > 0 else "tied"
            if x["loss_gap"] == 0:
                assert x["gap"] == 0
                count["same_loss"] += 1
            else:
                count[k] += 1
            if k not in examples:
                examples[k] = x
        assert (
            sum(count.values()) == len(items)
            and count["worse"] > 0
            and count["better"] > 0
            and count["tied"] > 0
        )
        result[label] = dict(
            n=len(items),
            effects=dict(count),
            examples=examples,
            all_mean_difference=sum(x["gap"] for x in items) / len(items),
        )
        write(d / ("allocation_" + label + ".csv"), rows_csv(items))
    selected = risk_fixture(F(7, 10), F(3, 10), F(3, 4), F(1, 2), F(1))
    result["example"] = selected
    options = []
    delta = 0
    eligible = 0
    different = 0
    for h, s, plans in decisions():
        a, b = plans["pass"], plans["collect"]
        if not s.passed and a.value.success > 0 and b.value.success > 0:
            eligible += 1
            if a.action != b.action:
                different += 1
        for g, z in plans.items():
            choices = {k: v.success for k, v in z.options}
            options.append(
                dict(
                    steps=h,
                    credits=s.credits,
                    owned=s.owned,
                    supported=s.supported,
                    passed=s.passed,
                    goal=g,
                    success=z.value.success,
                    action=z.action,
                    states=z.states,
                    reason=z.status,
                    values=json.dumps(choices, sort_keys=True, default=representation),
                )
            )
    assert len(options) == 768
    result["collection"] = dict(
        comparisons=len(options),
        nonterminal_with_both_reachable=eligible,
        different_first_choices=different,
    )
    write(d / "resource_choices.csv", rows_csv(options))
    write(
        d / "exact_results.json",
        json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True, default=representation)
        + "\n",
    )
    for label in ("first_tie", "last_tie"):
        print(label, result[label]["effects"], float(result[label]["all_mean_difference"]))
    print("PASS", result["collection"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O")
    run(Path(__file__).resolve().parent)
