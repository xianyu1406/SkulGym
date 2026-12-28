"""Reconcile the exact number of post-export Unity updates and chapter releases."""
from __future__ import annotations
import csv
from map_ending import inspect
from map_readback import need


def reconcile(report, markers, policy):
    need(policy in ("now","last"), "condition")
    n=report["controls"]
    trace=report["boundaries"]
    groups={}
    for v in trace:
        groups.setdefault(v["kind"],[]).append(v)
    for kind in ("export","quit","cleanup-start","cleanup-end","close"):
        need(len(groups.get(kind,[]))==1, "missing or double "+kind)
    export,quit_event,before,end,close=(groups[k][0]for k in ("export","quit","cleanup-start","cleanup-end","close"))
    expected=policy=="last" and quit_event["pending"]>0
    need([r["event"]for r in markers]==["selected","update","update","update","application-quit","shutdown"],
         "post-control sequence")
    for r in markers:
        need(r["order"]==policy and r["deferred"]==int(expected) and r["same"]==1 and r["controls"]==n,
             "chapter, action count or allocation")
    selected,first,second,third,requested,shutdown=markers
    ticks=[r["offset"]for r in markers]
    need(export["offset"]<=quit_event["offset"]<=ticks[0] and ticks==sorted(ticks)
         and shutdown["offset"]<=close["offset"], "control and update order")
    need(quit_event["pending"]==selected["pending"] and selected["pending"]>=0,"handoff at quit")
    need(first["unity"]-selected["unity"] in (0,1) and second["unity"]==first["unity"]+1 and
         third["unity"]==first["unity"]+2 and requested["unity"]==third["unity"],"three updates")
    lower=third if expected else selected
    upper=requested if expected else first
    need(lower["offset"]<=before["offset"]<=end["offset"]<=upper["offset"],"cleanup outside interval")
    need(lower["pending"]==before["pending"],"pending count at cleanup")
    need(all(r["done"]==n for r in trace if r["offset"]>=quit_event["offset"]), "unexpected new control")
    entered=[e for e in trace if e["kind"]=="entered" and e["offset"]>=quit_event["offset"]]
    stopped=[e for e in trace if e["kind"]=="load-end" and e["offset"]>=quit_event["offset"]]
    ms=1000/report["hz"]
    return dict(controls=n,arm=policy,deferred=expected,unity=[m["unity"]for m in markers],
                pending=[m["pending"]for m in markers],at_cleanup=before["pending"],room_at_quit=quit_event["room"],
                entered_after=len(entered),entered_before_cleanup=sum(v["offset"]<before["offset"]for v in entered),
                returned_after=len(stopped),returned_before_cleanup=sum(v["offset"]<before["offset"]for v in stopped),
                cleanup_delay_ms=(before["offset"]-quit_event["offset"])*ms,
                cleanup_ms=(end["offset"]-before["offset"])*ms,
                termination_ms=(close["offset"]-quit_event["offset"])*ms)


def review(folder,expected,policy):
    from exception_trace import digest
    p=folder/"closing-order.tsv"
    with p.open(encoding="utf-8-sig")as f:
        rows=[{k:v if k in ("event","order") else int(v)for k,v in z.items()}
              for z in csv.DictReader(f,delimiter="\t")]
    observed=inspect(folder,expected)
    status=reconcile(expected,rows,policy)
    return dict(trace=digest(p),timing=observed,sequence=status)
