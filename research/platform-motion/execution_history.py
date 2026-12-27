"""Compare forecast histories at identical recorded events. Do not alter the on-policy stream."""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

from actuation_trace import digest, emit

NAMES = ("assume", "prior", "pooled", "nested", "wide", "mixture")


def is_retry(first, current):
    if first is None:
        return False
    distance = current["tick"]-first["tick"]
    return bool(first["departed"] is False and first["later"]=="another_input"
                and first["episode"]==current["episode"] and first["room"]==current["room"]
                and first["version"]==current["version"] and first["form"]==current["form"]
                and first["action"]==current["action"] and current["prior"]=="stayed"
                and 0<distance<current["age"])


def audit(events, checks):
    record = {}
    for row in checks:
        key = row["episode"], int(row["tick"])
        if key in record:
            raise ValueError("duplicate C# forecast")
        record[key] = row
    previous, live, per = {}, defaultdict(list), defaultdict(list)
    items = []
    for a in events:
        k, t = a["episode"],a["tick"]
        if k in previous and previous[k]["tick"]>=t:
            raise ValueError("event order")
        if (k,t) not in record:
            raise ValueError("missing C# forecast")
        r = record.pop((k,t))
        if int(r["mask"]) != a["mask"]:
            raise ValueError("final buttons")
        pn,pw = float(r["narrow"]),float(r["wide"])
        if not (0 <= pn <= 1 and 0 <= pw <= 1 and 0<=int(r["narrowCount"])<=int(r["wideCount"])):
            raise ValueError("invalid readback")
        if a["departed"] is not None:
            if type(a["departed"]) is not bool:
                raise ValueError("label")
            per[k].append((abs(pn-a["predictions"]["nested"]),int(r["narrowCount"]),int(r["wideCount"])))
            if r["live"]:
                observed = float(r["live"])
                if not 0<=observed<=1:
                    raise ValueError("invalid live readback")
                live[k].append((t, observed, abs(pn-observed), abs(pw-observed)))
            item = dict(a, forecasts=dict(a["predictions"],wide=pw), repeat=is_retry(previous.get(k),a))
            items.append(item)
        previous[k] = a
    if record:
        raise ValueError("extra C# forecasts")
    compare = {}
    for k,v in live.items():
        compare[k] = dict(n=len(v))
        for i,mode in ((2,"narrow"),(3,"wide")):
            diff = [q[i] for q in v]
            compare[k][mode] = dict(differ=sum(d>1e-5 for d in diff),mean=statistics.fmean(diff),
                                    maximum=max(diff),first=next((q[0]for q in v if q[i]>1e-5),None))
    claims = {k:dict(n=len(v),max_error=max(q[0] for q in v),mismatch=sum(q[0]>1e-5 for q in v),
                     extra=max(q[2]-q[1] for q in v),not_consecutive=sum(index!=q[1]for index,q in enumerate(v)))
              for k,v in per.items()}
    return items, compare, claims


def evaluate(rows):
    output = {}
    for mode in NAMES:
        def prob(x):
            return x["forecasts"][mode]
        per = defaultdict(list)
        fired = []
        for x in rows:
            p = prob(x)
            if not 0<=p<=1:
                raise ValueError("probability")
            per[x["episode"]].append((int(x["departed"])-p)**2)
            if p<=.2:
                fired.append(x)
        errors = {k:statistics.fmean(v) for k,v in per.items()}
        output[mode] = dict(n=len(rows),episodes=len(per),
            brier=statistics.fmean(x for v in per.values()for x in v) if per else None,
            macro=statistics.fmean(errors.values()) if per else None,per_run=errors,
            caught=sum(not v["departed"] for v in fired),incorrect=sum(v["departed"] for v in fired),
            later=sum(v["later"]=="departed" for v in fired))
    return dict(n=len(rows),stayed=sum(not r["departed"] for r in rows),models=output)


def compare_history(events, checks):
    aligned, live, replay = audit(events, checks)
    groups = {}
    for condition in ("all","after","prior_outside","discovery","other","same"):
        selected = [v for v in aligned if condition=="all" or condition==v["group"]
                     or condition=="after" and v["group"]!="discovery"]
        groups[condition] = dict(all=evaluate(selected),start=evaluate([r for r in selected if not r["repeat"]]),
                                 repeat=evaluate([r for r in selected if r["repeat"]]),
                                 first=evaluate([r for r in selected if r["first"]]))
    return dict(live=live,reproduction=replay,matched=not any(x["mismatch"]for x in replay.values()),
                groups=groups,observed=len(aligned),missing=len(events)-len(aligned),
                repeats=[[r["episode"],r["tick"]] for r in aligned if r["repeat"]],
                scope="Recorded commands only. A missed takeoff does not imply a saving from skipping a button.")


if __name__=="__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    for k in ("events","record","output"):
        arg.add_argument(k,type=Path)
    opts=arg.parse_args()
    data=json.loads(opts.events.read_bytes())
    with opts.record.open(encoding="utf-8-sig") as f:
        result=compare_history(data,csv.DictReader(f,delimiter="\t"))
    result["bindings"]=dict(events=digest(opts.events),check=digest(opts.record),tool=digest(Path(__file__)),
                            detector=digest(Path(__file__).with_name("ReplayExecution.cs")))
    emit(result,opts.output)
    print("cross-language",result["matched"],result["observed"],"retries",len(result["repeats"]))
    for k,v in result["live"].items():
        print(k,v)
