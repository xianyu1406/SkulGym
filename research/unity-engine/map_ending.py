"""Distinguish the capture endpoint, a pending handover and an exception in shutdown."""
from __future__ import annotations

import csv
from map_readback import need, observe


def pending_stage(watch):
    """Classify only what is seen at or before the quit request."""
    index, = [i for i,m in enumerate(watch) if m["kind"]=="quit"]
    inputs = watch[:index+1]
    stamp = inputs[-1]
    stack = []
    for i,v in enumerate(inputs):
        if v["kind"] == "load-start":
            stack.append(i)
        elif v["kind"] == "load-end":
            need(stack, "unmatched transition end")
            stack.pop()
        if v["kind"] in ("load-start","load-end","quit"):
            need(v["pending"] == len(stack),"load balance")
    start = stack[-1] if stack else None
    rows = [] if start is None else [m for m in inputs[start:] if m["kind"]=="observation"]
    blanks = [j for j,m in enumerate(rows) if not m["map"]]
    fresh = [m for j,m in enumerate(rows) if blanks and j>blanks[-1] and m["map"]]
    old = inputs[start]["map"] if stack else None
    if not stack:
        phase = "idle"
    elif len(stack)>1:
        phase = "nested"
    elif not stamp["map"]:
        phase = "empty"
    elif fresh:
        phase = "reappeared"
    elif old and old == stamp["map"]:
        phase = "previous"
    else:
        phase = "unresolved"
    return dict(pending=len(stack), phase=phase, initial=old, final=stamp["map"],
                blocked=stamp["blocked"], dialogue=stamp["dialogue"],
                load=inputs[start]["tick"] if stack else None,
                first_blank=rows[blanks[0]]["tick"] if blanks else None,
                visible_again=fresh[0]["tick"] if fresh else None,
                elapsed_visible=stamp["done"]-fresh[0]["tick"] if fresh else None,
                room=stamp["room"], controls=stamp["done"])


def attribute(events):
    def one(e):
        if e["during_application"]:
            return "active"
        if not e["after_control"]:
            return "unresolved"
        if not e["after_quit"]:
            return "before_quit"
        if e["since_cleanup_start_ms"] is None or e["since_cleanup_start_ms"]<0:
            return "after_request"
        if e["since_cleanup_end_ms"] is None or e["since_cleanup_end_ms"]<0:
            return "in_cleanup"
        return "after_cleanup"
    return [dict(stage=one(e),**e) for e in events]


def inspect(path, known=None):
    report = observe(path)
    if known is not None:
        need(known==report, "prior evidence mismatch")
    need(report["valid"], "unbound exception")
    with (path/"transition-watch.tsv").open(encoding="utf-8-sig") as src:
        watch=[{k: v if k in ("kind","map") else int(v) for k,v in r.items()}
               for r in csv.DictReader(src,delimiter="\t")]
    stop=pending_stage(watch)
    need(stop["controls"]==report["controls"],"budget")
    return dict(endpoint=stop, events=attribute(report["timing"]), paired=report["valid"],
                source=report["source"], exception_log=report["alerts"]["original"],
                after_quit_end=sum(r["kind"]=="load-end" and r["offset"]>next(m["offset"]for m in watch if m["kind"]=="quit")
                                    for r in report["boundaries"]))
