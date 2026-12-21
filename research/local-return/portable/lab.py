"""Offline utilities. Only read an explicitly named local file. No browser/game access."""

import argparse
import csv
import gzip
import json
from pathlib import Path


def read_rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig") as f:
        return [json.loads(line) for line in f if line.strip()]


def check_events(path):
    from decision_evidence import evaluate, summary

    rows = read_rows(path)
    result = evaluate(rows)
    return dict(
        events=len(rows),
        units=len({x["unit"] for x in rows}),
        episodes=len({x["episode"] for x in rows}),
        by_branch=summary(result),
        audit=result,
    )


def check_partition(path):
    from lineage_check import evaluate

    plan = json.loads(path.read_bytes())
    if not plan.get("requirements"):
        raise ValueError("Specify the isolation requirements to audit")
    return evaluate(plan)


def check_pair(path, reference, candidate):
    from paired import compare

    with path.open(encoding="utf-8-sig", newline="") as f:
        return compare(csv.DictReader(f), reference, candidate)


def check_goal(path):
    from decision_evidence import target_state

    q = json.loads(path.read_bytes())
    return target_state(q["before"], q["target"], q["after"])


def check_stages(path, left, right):
    from attrition import compare_stages
    from coverage_core import analyze

    if left == right:
        raise ValueError("Provide two different arms")
    q = json.loads(path.read_bytes())
    result = analyze(q["rows"], left, right, q["dimensions"])
    result["required"] = compare_stages(q["rows"], left, right)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for k in ["events", "partitions", "goal", "paired", "required"]:
        arg = sub.add_parser(k)
        arg.add_argument("path", type=Path)
        if k == "paired":
            arg.add_argument("reference")
            arg.add_argument("candidate")
        if k == "required":
            arg.add_argument("left")
            arg.add_argument("right")
    a = parser.parse_args()
    if a.mode == "events":
        result = check_events(a.path)
    elif a.mode == "partitions":
        result = check_partition(a.path)
    elif a.mode == "goal":
        result = check_goal(a.path)
    elif a.mode == "paired":
        result = check_pair(a.path, a.reference, a.candidate)
    else:
        result = check_stages(a.path, a.left, a.right)
    print(
        json.dumps(
            result, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True
        )
    )
    if a.mode == "partitions" and any(
        q["status"] != "disjoint" for q in result["checks"].values()
    ):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
