"""Compare the same passive damage fields against native callback amounts.

The fight is not replayed. These calculations can only distinguish numeric
representations at the callback. Equipment attributes and enemy mitigation
may have been applied before, between or after the reported fields.
"""
from collections import Counter, defaultdict
from itertools import combinations
import math
import statistics

from observation_packets import DFIELDS, need


CANDIDATES = ("base", "percent", "multiplier", "neutral_sum", "product", "increment")
PROFILE = ("base", "percent", "multiplier", "raw")


def values(p):
    b, x, y = p["base"], p["percent"], p["multiplier"]
    return dict(zip(CANDIDATES, (b, b * x, b * y, b * (x + y - 1), b * x * y, b * (1 + x) * y), strict=True))


def finite(p):
    return all(math.isfinite(p[k]) for k in DFIELDS[-12:-2]) and all(map(math.isfinite, values(p).values()))


def evaluate(prediction, truth):
    """Avoid hiding a half-point boundary. Report both arithmetic policies."""
    need(len(prediction) == len(truth) and all(map(math.isfinite, prediction + truth)), "finite aligned rows")
    residuals = [p - y for p, y in zip(prediction, truth, strict=True)]
    error = [abs(r) for r in residuals]
    n = len(error)
    close = sum(math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6) for a, b in zip(prediction, truth, strict=True))
    return dict(n=n, exact=error.count(0), close=close, below_half=sum(e < .5 for e in error),
                at_half=sum(e == .5 for e in error), floor=sum(math.floor(a) == b for a, b in zip(prediction, truth)),
                nearest_even=sum(round(a) == b for a, b in zip(prediction, truth)),
                nearest_up=sum(math.floor(a + .5) == b for a, b in zip(prediction, truth)),
                bias=statistics.fmean(residuals) if n else None,
                mae=statistics.fmean(error) if n else None,
                median=statistics.median(error) if n else None,
                p95=sorted(error)[math.ceil(.95 * n) - 1] if n else None, worst=max(error) if n else None)


def fit(rows, pairs=False):
    need(all(finite(r) for r in rows), "invalid field in comparison")
    outcomes = [r["raw"] for r in rows]
    preds = [values(r) for r in rows]
    features = {name: [r[name] for r in rows] for name in PROFILE}
    cases = dict(n=len(rows), integers=sum(float(p).is_integer() for p in outcomes),
                 features={k: dict(distinct=len(set(v)), zero=v.count(0), neutral=v.count(1),
                                   low=min(v, default=None), high=max(v, default=None)) for k, v in features.items()},
                 errors={name: evaluate([p[name] for p in preds], outcomes) for name in CANDIDATES})
    if pairs:
        scans = {}
        for a, b in combinations(CANDIDATES, 2):
            subset = [(r, x) for r, x in zip(preds, outcomes, strict=True) if
                      not math.isclose(r[a], r[b], rel_tol=1e-6, abs_tol=1e-6)]
            unique = [(r, y) for r, y in subset if round(r[a]) != round(r[b])]
            scans[a + "/" + b] = dict(
                distinct=len(subset), round_distinct=len(unique),
                closer_a=sum(abs(r[a] - y) < abs(r[b] - y) for r, y in subset),
                closer_b=sum(abs(r[b] - y) < abs(r[a] - y) for r, y in subset),
                match_a=sum(round(r[a]) == y for r, y in unique),
                match_b=sum(round(r[b]) == y for r, y in unique))
        cases["differences"] = scans
    return cases


def categories(rows, name):
    groups = defaultdict(list)
    for r in rows:
        groups[str(r[name])].append(r)
    return {label: fit(values) for label, values in sorted(groups.items())}


def profile(rows):
    """Retain denominators, crossed strata, and dependence within target and tick."""
    counts = Counter()
    victims = defaultdict(list)
    ticks = defaultdict(set)
    clean, unusual = [], []
    for p in rows:
        side = "in" if p["incoming"] else "out"
        counts[side] += 1
        counts[side + "_zero"] += p["raw"] == 0
        counts[side + "_false"] += not p["result"]
        counts[side + "_crit"] += p["critical"]
        counts[side + "_extra"] += p["fixed"] != 0
        counts[side + "_projectile"] += p["projectile"] != 0
        if not finite(p):
            counts[side + "_nonfinite"] += 1
            unusual.append(p["index"])
            continue
        if not p["incoming"]:
            victims[p["victim"]].append(p)
            ticks[p["tick"]].add(p["victim"])
            counts["out_clipped"] += p["credit"] < p["raw"]
        clean.append(p)
    out = [p for p in clean if not p["incoming"]]
    common = [p for p in out if not p["critical"] and p["fixed"] == 0]
    received = [p for p in clean if p["incoming"]]
    classes = {
        "player_basic_stratum": common,
        "player_two_vary": [p for p in common if p["percent"] != 1 and p["multiplier"] != 1 and p["base"] != 0],
        "player_nonzero_percent": [p for p in common if p["percent"] != 0],
        "player_false": [p for p in common if not p["result"]],
        "player_clipped": [p for p in common if p["raw"] > p["credit"]],
        "player_uncapped": [p for p in common if p["raw"] == p["credit"]],
        "player_projectile": [p for p in common if p["projectile"] != 0],
        "player_body": [p for p in common if not p["projectile"]],
        "player_critical_no_extra": [p for p in out if p["critical"] and not p["fixed"]],
        "player_with_fixed": [p for p in out if p["fixed"] != 0],
        "incoming": received,
        "incoming_positive": [p for p in received if p["raw"] > 0],
        "incoming_basic_positive": [p for p in received if p["raw"] > 0 and not p["critical"] and not p["fixed"]],
    }
    need(len(common) + len(classes["player_critical_no_extra"]) + len(classes["player_with_fixed"]) == len(out),
         "partition failed")
    totals = [dict(victim=k, first=v[0]["tick"], last=v[-1]["tick"], n=len(v),
                   raw=math.fsum(p["raw"] for p in v), credited=math.fsum(p["credit"] for p in v),
                   capped=sum(p["raw"] > p["credit"] for p in v)) for k, v in sorted(victims.items())]
    return dict(counts=dict(counts), nonfinite=unusual, targets=totals, multi_target_ticks=sum(len(v) > 1 for v in ticks.values()),
                total_ticks=len(ticks), credited=math.fsum(p["credit"] for p in out), raw=math.fsum(p["raw"] for p in out),
                strata={k: fit(v, k in ("player_basic_stratum", "incoming_basic_positive")) for k, v in classes.items()},
                by={k: categories(common, k) for k in ("attribute", "motion", "attack")})
