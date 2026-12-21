"""Small paired offline checks. Requires Python >= 3.11, standard library only."""

from __future__ import annotations
from collections import Counter
from dataclasses import asdict
from pathlib import Path
import argparse, csv, hashlib, json, math, platform, random, statistics, sys, time
from fieldkit import FailureMemory, shortest_path, ProgressMonitor, reconcile
from fixtures import terrain, workflow, SimQueue, ledger


def canonical(x):
    return json.dumps(
        x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def fingerprint(v):
    return hashlib.sha256(canonical(v)).hexdigest()


def reach(instance, method, cfg):
    memory = FailureMemory(method, cfg["ttl"])
    here = instance.start
    attempts = Counter()
    nodes = {here}
    waits = 0
    backtrack = 0
    expanded = 0
    repeated = 0
    failed = 0
    stepped = 0
    reason = "timeout"
    history = []
    for tick in range(cfg["action_limit"]):
        route = shortest_path(instance.visible, here, instance.goal, memory.blocked(tick))
        expanded += route.expanded
        nxt = route.next_node
        if nxt is None:
            # The controller can wait under a transient exclusion. A permanent
            # rejection with no alternative ends as failure and stays in n.
            if not route.path and method in ("last", "leased") and memory.until:
                waits += 1
                history.append([here, None, "wait"])
                continue
            reason = "no_path"
            break
        if instance.attempt(here, nxt, tick):
            memory.success(here, nxt, tick)
            stepped += 1
            backtrack += int(nxt in nodes)
            nodes.add(nxt)
            history.append([here, nxt, "arrived"])
            here = nxt
            if here == instance.goal:
                reason = "goal"
                break
        else:
            repeated += int(attempts[here, nxt] > 0)
            attempts[here, nxt] += 1
            failed += 1
            memory.fail(here, nxt, tick)
            history.append([here, nxt, "blocked"])
    return dict(
        goal=int(reason == "goal"),
        status=reason,
        actions=len(history),
        failed=failed,
        repeated=repeated,
        wait=waits,
        steps=stepped,
        expanded=expanded,
        backtrack=backtrack,
    ), history


def run_queue(jobs, method, cfg):
    # Only the environment sees job internals. The controller receives one
    # public stage count and the response to its previous action.
    device = SimQueue(jobs)
    detector = ProgressMonitor(cfg["delay_threshold"])
    owner = "local_batch"
    action = "advance"
    done = 0
    history = []
    stalled = 0
    inspections = 0
    repaired = 0
    attempts = 0
    reason = "timeout"
    for tick in range(cfg["budget"]):
        prior = done
        done, response = device.call(action)
        history.append([action, done, response])
        if done == cfg["jobs"]:
            reason = "goal"
            break
        if action == "inspect":
            inspections += 1
            recommendation = detector.inspected(owner, tick, response, may_repair=True)
            action = recommendation.action
            if action == "escalate":
                reason = "escalated"
                break
        elif action == "repair":
            repaired += 1
            action = "advance"
        else:
            attempts += 1
            stalled += int(prior == done)
            recommendation = detector.observe(owner, tick, done)
            if method == "progress":
                action = recommendation.action
            elif method == "periodic" and attempts % cfg["period"] == 0:
                action = "inspect"
            elif method == "eager" and prior == done:
                action = "inspect"
            else:
                action = "advance"
    return dict(
        goal=int(reason == "goal"),
        status=reason,
        actions=len(history),
        stall=stalled,
        completed=done,
        inspections=inspections,
        repairs=repaired,
        unverified_repairs=0,
    ), history


def run_log(entry, method, cfg):
    start, end, stream = entry
    decision = reconcile(start, end, stream, method)
    return dict(
        detected=int(not decision.accepted),
        status="ok" if decision.accepted else "flag",
        actions=decision.read,
        flags=len(decision.issues),
    ), list(decision.issues)


def paired(rows, test, control, metric, limits):
    paired_differences = []
    for x in rows:
        paired_differences.append(x[test][metric] - x[control][metric])
    n = len(paired_differences)
    wins = paired_differences.count(1)
    loses = paired_differences.count(-1)
    k = wins + loses
    if k:
        p = min(1.0, 2 * sum(math.comb(k, i) for i in range(min(wins, loses) + 1)) / 2**k)
    else:
        p = 1.0
    rng = random.Random(limits["bootstrap_seed"])
    boot = sorted(
        sum(rng.choices(paired_differences, k=n)) / n for i in range(limits["replicates"])
    )
    lo, hi = boot[int(0.025 * len(boot))], boot[math.ceil(0.975 * len(boot)) - 1]
    delta = sum(paired_differences) / n
    return dict(
        test=test,
        baseline=control,
        metric=metric,
        n=n,
        better=wins,
        worse=loses,
        tie=n - k,
        difference=delta,
        interval=[lo, hi],
        paired_p=p,
    )


def results(kind, suite, cfg, seed0, limits, number=None):
    instance_builder, run = {
        "route": (terrain, reach),
        "workflow": (workflow, run_queue),
        "ledger": (ledger, run_log),
    }[kind]
    methods = cfg["methods"]
    rows = []
    records = []
    costs = []
    examples = []
    seen = set()
    selected = cfg["primary"]["comparison"]
    for order in range(number or cfg["count"]):
        seed = seed0 + order
        instance = instance_builder(cfg, suite, seed)
        if kind == "route":
            token = [
                instance.visible,
                instance.start,
                instance.goal,
                sorted(instance.release.items()),
            ]
        elif kind == "workflow":
            token = [asdict(v) for v in instance]
        else:
            token = [instance[0], instance[1], [asdict(v) for v in instance[2]]]
        mark = fingerprint(token)
        item = {}
        logs = {}
        for m in methods[order % len(methods) :] + methods[: order % len(methods)]:
            start = time.process_time_ns()
            stat, trace = run(instance, m, cfg)
            elapsed = time.process_time_ns() - start
            item[m] = stat
            logs[m] = trace
            costs.append(dict(task=kind, suite=suite, seed=seed, arm=m, cpu_ns=elapsed))
        # No exclusions. Example selection is for debugging only.
        rows.append(item)
        records.append(
            dict(
                task=kind,
                suite=suite,
                seed=seed,
                case_hash=mark,
                stats=item,
                trace_ids={m: fingerprint(h) for m, h in logs.items()},
            )
        )
        delta = (
            item[selected[0]][cfg["primary"]["measure"]]
            - item[selected[1]][cfg["primary"]["measure"]]
        )
        cat = (
            "test_better"
            if delta > 0
            else "test_worse"
            if delta < 0
            else "tie_" + item[selected[0]]["status"]
        )
        if cat not in seen:
            seen.add(cat)
            examples.append(dict(seed=seed, category=cat, case_hash=mark, case=token, trace=logs))
    base = {}
    for m in methods:
        base[m] = {k: sum(x[m][k] for x in rows) for k in rows[0][m] if k != "status"}
        base[m]["ends"] = dict(Counter(x[m]["status"] for x in rows))
        base[m]["cpu_ns"] = sum(x["cpu_ns"] for x in costs if x["arm"] == m)
        base[m]["median_cpu_ns"] = statistics.median(x["cpu_ns"] for x in costs if x["arm"] == m)
    pairs = [
        paired(rows, selected[0], other, cfg["primary"]["measure"], limits)
        for other in methods
        if other != selected[0]
    ]
    flag = suite == cfg["primary"]["suite"]
    summ = dict(
        n=len(rows),
        arms=base,
        primary=flag,
        comparisons=pairs,
        distinct_inputs=len({r["case_hash"] for r in records}),
    )
    if flag:
        t = next(x for x in pairs if x["baseline"] == selected[1])
        summ["primary_pass"] = bool(
            t["difference"] >= limits["min_absolute_effect"]
            and t["interval"][0] > 0
            and t["paired_p"] < limits["alpha"] / limits["family_count"]
        )
    return summ, records, costs, examples


def bench(plan_path, dst, dev=False):
    config = json.loads(plan_path.read_bytes())
    destination = Path(dst).resolve()
    root = Path(__file__).resolve().parent
    if destination.exists():
        raise FileExistsError("Use an empty new path")
    destination.mkdir(parents=True)
    summary = {}
    allcases = []
    latencies = []
    samples = {}
    t0 = time.perf_counter()
    for name in ("route", "workflow", "ledger"):
        cfg = config[name]
        tests = summary[name] = {}
        for suite, seed in cfg["suites"].items():
            # Development-only runs are synthetic checks at five tiny seeds.
            if dev:
                reduced = []
                for init in config["limits"]["development_seeds"]:
                    _, rr, _, _ = results(name, suite, cfg, init, config["limits"], 1)
                    reduced.extend(rr)
                allcases += reduced
                continue
            result, records, timings, examples = results(name, suite, cfg, seed, config["limits"])
            allcases += records
            latencies += timings
            tests[suite] = result
            samples[name + "_" + suite] = examples
            print(
                name,
                suite,
                result["n"],
                {m: v[cfg["primary"]["measure"]] for m, v in result["arms"].items()},
                flush=True,
            )
    if not dev:
        assert len({r["seed"] for r in allcases}) == len(allcases)
        assert len(allcases) == sum(config[n]["count"] * len(config[n]["suites"]) for n in summary)
        assert summary["ledger"]["clean"]["arms"]["linked"]["detected"] == 0
    stats = dict(
        execution="development" if dev else "evaluation",
        n_cases=len(allcases),
        n_runs=sum(len(item["stats"]) for item in allcases),
        plan_sha256=hashlib.sha256(plan_path.read_bytes()).hexdigest(),
        program={
            p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (
                Path(__file__),
                root / "fixtures.py",
                *sorted((root / "fieldkit").glob("*.py")),
            )
        },
        python=sys.version,
        platform=platform.platform(),
        cases_sha256=fingerprint(allcases),
        wall_s=time.perf_counter() - t0,
        results=summary,
    )
    for name, o in (("summary", stats), ("traces", samples)):
        (destination / (name + ".json")).write_text(
            json.dumps(o, ensure_ascii=False, sort_keys=True, indent=1, allow_nan=False) + "\n",
            encoding="utf8",
            newline="\n",
        )
    with (destination / "cases.jsonl").open("x", encoding="utf8", newline="\n") as f:
        for c in allcases:
            f.write(canonical(c).decode() + "\n")
    if latencies:
        with (destination / "timing.csv").open("x", encoding="utf8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(latencies[0]))
            w.writeheader()
            w.writerows(latencies)
    print(
        stats["execution"],
        stats["n_cases"],
        stats["n_runs"],
        stats["cases_sha256"],
        round(stats["wall_s"], 3),
        flush=True,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use default Python without -O")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--plan", type=Path, default=Path(__file__).resolve().parents[1] / "试验/预注册.json"
    )
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--dev", action="store_true")
    params = p.parse_args()
    bench(params.plan, params.out, params.dev)
