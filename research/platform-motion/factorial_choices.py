"""Measure which components change a choice at the same recorded decision.

A physical outcome after executing another action is not supplied or inferred.
The scope of one input cube is one decision, including a fixed external context.
"""
from __future__ import annotations
from collections import Counter
from itertools import permutations
from math import factorial, isfinite


def cube(factors, rows):
    """Build a complete binary factor experiment. Never fill a missing cell."""
    factors=tuple(factors)
    if not 1<=len(factors)<=6 or len(set(factors))!=len(factors) or any(not isinstance(s,str) or not s for s in factors):
        raise ValueError("factor names")
    size=1<<len(factors)
    result={}
    for bits,value in rows:
        if type(bits) is not int or not 0<=bits<size or bits in result or value is None:
            raise ValueError("invalid cell")
        if not isinstance(value,(int,str,tuple)):
            raise ValueError("provide a discrete observation or numeric tuple")
        if isinstance(value,tuple) and (not value or not all(isinstance(v,(float,int)) and isfinite(v) for v in value)):
            raise ValueError("expected a nonempty tuple of finite numbers")
        result[bits]=value
    if len(result)!=size:
        raise ValueError("incomplete matched comparison")
    return result


def local(factors, rows):
    """Full-system removal, all contexts, and order-averaged agreement effects.

    Agreement with the intact implementation is just one measured property.
    A negative marginal is possible and should be retained.
    """
    factors=tuple(factors)
    table=cube(factors,rows)
    full=len(table)-1
    agreement={i:int(x==table[full])for i,x in table.items()}
    evidence={}
    for index,name in enumerate(factors):
        b=1<<index
        switched=[i for i in range(full+1) if not i&b and table[i]!=table[i|b]]
        evidence[name]=dict(removed=(full^b) in switched,some=bool(switched),
                         changed_when_off=switched,agreement_delta_sum=0)
    total=factorial(len(factors))
    for order in permutations(range(len(factors))):
        i=0
        for j in order:
            u=i | (1<<j)
            evidence[factors[j]]["agreement_delta_sum"]+=agreement[u]-agreement[i]
            i=u
    if sum(r["agreement_delta_sum"]for r in evidence.values())!=(agreement[full]-agreement[0])*total:
        raise ArithmeticError("contribution accounting")
    return dict(components=evidence,permutations=total,base_matches=bool(agreement[0]),
                agreement=[agreement[i]for i in range(full+1)],all_same=len(set(table.values()))==1)


def summarize(factors, observations):
    factors=tuple(factors)
    if not observations:
        raise ValueError("no matched decision")
    unit={}
    for key,rows in observations:
        if key in unit:
            raise ValueError("duplicate decision or unseparated nuisance strata")
        unit[key]=local(factors,rows)
    if not unit:
        raise ValueError("no usable decision")
    totals={}
    for f in factors:
        reports=[v["components"][f]for v in unit.values()]
        counts=Counter(i for v in reports for i in v["changed_when_off"])
        units=factorial(len(factors))
        totals[f]=dict(removal=sum(t["removed"]for t in reports),any_context=sum(t["some"]for t in reports),
                       by_other_inputs={str(i):counts[i]for i in range(1<<len(factors))if not i&(1<<factors.index(f))},
                       mean_order_agreement_total=sum(t["agreement_delta_sum"]for t in reports)/units)
    return dict(n=len(unit),unchanged=sum(t["all_same"]for t in unit.values()),total=totals,
                scope="Change of decision or agreement, never gain in game utility.")
