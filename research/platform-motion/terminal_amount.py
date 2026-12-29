"""Retrospective amount diagnostics. A last receipt is not proof of death.

All terminal flags use later observations and must never be returned to a
controller. Double precision is primary. Single precision is a sensitivity
check on the final value only, not a model of the original calculation.
"""
import math
import struct

from observation_packets import need
from contact_terms import CANDIDATES, finite, values, evaluate


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def errors(pred, raw):
    v = evaluate(pred, raw)
    near = [q for q in pred if abs(q - round(q)) <= 1e-5]
    v.update(ceiling=sum(math.ceil(x) == y for x, y in zip(pred, raw)),
             as_float=sum(math.ceil(f32(x)) == y for x, y in zip(pred, raw)),
             rounding_diff=sum(math.ceil(x) != math.ceil(f32(x)) for x in pred),
             near_integer=len(near), target_below=sum(y < math.ceil(x) for x, y in zip(pred, raw)),
             target_above=sum(y > math.ceil(x) for x, y in zip(pred, raw)),
             shortage=math.fsum(max(0, math.ceil(x) - y) for x, y in zip(pred, raw)),
             excess=math.fsum(max(0, y - math.ceil(x)) for x, y in zip(pred, raw)))
    need(v["ceiling"] + v["target_below"] + v["target_above"] == v["n"], "coverage")
    return v


def grade(rows):
    matrix = [values(p) for p in rows]
    raw = [p["raw"] for p in rows]
    return dict(n=len(rows), target_count=len({p["victim"] for p in rows}), credited=math.fsum(p["credit"] for p in rows),
                callback=math.fsum(raw), percent=sorted({p["percent"] for p in rows}),
                varied=sum(p["percent"] != 1 and p["multiplier"] != 1 and p["base"] != 0 for p in rows),
                errors={k: errors([q[k] for q in matrix], raw) for k in CANDIDATES},
                separated=sum(math.ceil(q["neutral_sum"]) != math.ceil(q["product"]) for q in matrix),
                signed=sum(math.ceil(q["neutral_sum"]) == y for q, y in zip(matrix, raw)
                           if math.ceil(q["neutral_sum"]) != math.ceil(q["product"])),
                multiplied=sum(math.ceil(q["product"]) == y for q, y in zip(matrix, raw)
                               if math.ceil(q["neutral_sum"]) != math.ceil(q["product"])))


def case(p, last):
    predicted = values(p)["product"] * (p["crit_factor"] * p["crit_percent"] if p["critical"] else 1)
    return dict(**p, product=predicted, ceiling=math.ceil(predicted), rounded32=math.ceil(f32(predicted)),
                last=last, drift=p["raw"] - math.ceil(predicted))


def analysis(packets):
    out = [x for x in packets if not x["incoming"]]
    need(all(x["index"] == i for i, x in enumerate(packets)), "order")
    last = {p["victim"]: p["index"] for p in out}
    known = [x for x in out if finite(x)]
    tagged = [case(r, last[r["victim"]] == r["index"]) for r in known]
    plain = [p for p in tagged if not p["critical"] and not p["fixed"]]
    crit = [p for p in tagged if p["critical"] and not p["fixed"]]
    fixed = [p for p in tagged if p["fixed"]]
    groups = {"all": plain, "later": [r for r in plain if not r["last"]], "last": [r for r in plain if r["last"]]}
    result = {k: grade(v) for k, v in groups.items()}
    def check(group):
        return errors([r["product"] for r in group], [r["raw"] for r in group])
    critical = {label: check([r for r in crit if marker is None or r["last"] == marker])
                for label, marker in (("all", None), ("later", False), ("last", True))}
    need(len(out) == len(tagged) + sum(not finite(x) for x in out) and
         len(tagged) == len(plain) + len(crit) + len(fixed) and len(plain) == len(groups["last"]) + len(groups["later"]),
         "eligibility accounting")
    return dict(n=len(out), victims=len(last), unknown=[x["index"] for x in out if not finite(x)], ordinary=result,
                mismatched=[p for p in plain if p["drift"]], critical=critical,
                all_critical=crit, fixed=fixed, rounding_examples=[p for p in plain if p["ceiling"] != p["rounded32"]])
