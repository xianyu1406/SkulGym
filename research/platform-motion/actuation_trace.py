"""Conservative, offline adapter for an action-to-response forecast. Never issues buttons."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import struct
import time
from collections import Counter, defaultdict, namedtuple
from itertools import chain
from pathlib import Path

import actuation
from actuation import Context, Estimator, METHODS, score
from terrain_split import fingerprint

JUMP = 16
KNOWN = 262143
ALLOWED = 1 | 2 | 8 | JUMP
FIELDS = "tick room version head action requested ground mask held sampled inputLock actorReady ceiling y shownHp".split()
Record = namedtuple("Record", FIELDS)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def validate_shape(q):
    if (not all(q[k] for k in ("groups", "source")) or
            sorted(chain.from_iterable(q["groups"].values())) != sorted(q["source"])):
        raise ValueError("overlap or missing stream")
    if any(not k.isascii() or not k.replace("_", "").isalnum() for k in q["source"]):
        raise ValueError("stream name")


def layouts(path):
    decks = defaultdict(dict)
    with path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["kind"] != "ground":
                continue
            key = int(r["room"]), int(r["version"])
            i = int(r["id"])
            if i in decks[key]:
                raise ValueError("ambiguous map")
            decks[key][i] = (*[float(r[z]) for z in ("left","right","y")], int(r["flags"]))
    return {k: fingerprint(v.values()) for k,v in decks.items()}


def stream(path, tape):
    if not tape or len(tape)%4:
        raise ValueError("command size")
    with path.open(encoding="utf-8-sig") as f:
        items = csv.reader(f, delimiter="\t")
        header = next(items)
        idx = [header.index(name) for name in FIELDS]
        # Some releases reused "left" for a wall bit and for departure.
        # Never infer an ambiguous field by the position of its last use.
        if any(header.count(k) != 1 for k in FIELDS):
            raise ValueError("ambiguous input column")
        previous = -1
        for x in items:
            if len(x)!=len(header):
                raise ValueError("row width")
            row = [x[k] for k in idx]
            r = Record(*(int(v) if i not in (3,4,13,14) else float(v) if i>=13 else v
                         for i,v in enumerate(row)))
            if (r.tick <= previous or 4*(r.tick+1)>len(tape) or
                struct.unpack_from("<I",tape,4*r.tick)[0]!=r.mask or
                not math.isfinite(r.y) or not math.isfinite(r.shownHp) or not 0<=r.mask<=KNOWN or
                any(v not in (0,1)for v in (r.requested,r.ground,r.inputLock,r.actorReady,r.ceiling))):
                raise ValueError("inconsistent telemetry at "+str(r.tick))
            previous = r.tick
            yield r


def valid(r):
    return bool(r.head and not r.inputLock and r.actorReady and r.shownHp>0 and r.sampled==KNOWN)


def context_match(a,b):
    return a.room==b.room and a.version==b.version and a.head==b.head


def is_jump(a):
    return a.ground and a.requested and (a.mask & JUMP) and not (a.held & JUMP)


def qualify(a):
    if a.mask & ~ALLOWED:
        return "other_buttons"
    if not valid(a):
        return "before_unavailable"
    if a.ceiling:
        return "ceiling_before"
    return None


def response(a,b):
    if b is None or b.tick != a.tick+1:
        return None,"gap"
    if not context_match(a,b):
        return None,"changed"
    if b.sampled!=KNOWN or b.held!=a.mask:
        return None,"unconfirmed"
    if not valid(b):
        return None,"after_unavailable"
    if b.ceiling:
        return None,"ceiling_after"
    if not b.ground:
        return True,"departed"
    if abs(b.y-a.y)<.06:
        return False,"stayed"
    return None,"movement_ambiguous"


def delayed(records,i):
    first = records[i]
    for delta in range(2,62):
        if i+delta>=len(records):
            return "censored"
        q = records[i+delta]
        if (q.tick!=first.tick+delta or not context_match(first,q) or not valid(q)
                or q.held != records[i+delta-1].mask):
            return "censored"
        # Observation precedes the command at q.tick.
        if not q.ground:
            return "departed"
        if q.mask & JUMP and not q.held & JUMP:
            return "another_input"
    return "stayed_61"


def run_stream(records, maps, tape, origin):
    machine = Estimator()
    seen = set()
    forms = set()
    events, omissions = [], Counter()
    age, before, past = 0, None, "unknown"
    prefix = hashlib.sha256(origin.encode())
    position = 0
    for i,r in enumerate(records):
        if r.head:
            forms.add(r.head)
        adjacent = bool(before and r.tick==before.tick+1 and context_match(r,before)
                        and valid(before) and valid(r) and r.held==before.mask)
        if not adjacent:
            past = "unknown"
        age = age+1 if adjacent and r.action==before.action else 1
        before = r
        if not is_jump(r):
            continue
        skip = qualify(r)
        if skip:
            omissions[skip] += 1
            continue
        c = Context(r.head, r.action, age, bool(r.mask&8), past)
        forecast = machine.forecast(c)
        prefix.update(tape[position:4*(r.tick+1)])
        position = 4*(r.tick+1)
        identity = (r.head, r.action)
        event = dict(tick=r.tick, form=r.head, action=r.action, age=age, down=c.alternate,
            prior=past, first=identity not in seen, room=r.room, version=r.version, mask=r.mask,
            prefix=prefix.hexdigest(), layout=maps.get((r.room,r.version)), predictions=forecast)
        label, status = response(r, records[i+1] if i+1<len(records) else None)
        machine.resolve(label)
        if label is not None:
            seen.add(identity)
        past = "unknown" if label is None else status
        event.update(status=status, departed=label)
        events.append(event)
    # Later motion is an outcome diagnostic. It cannot enter the prediction loop.
    index = {r.tick:i for i,r in enumerate(records)}
    for e in events:
        e["later"] = delayed(records,index[e["tick"]]) if e["departed"] is False else None
    return dict(events=events, excluded=dict(omissions), eligible=len(events),
                total=len(events)+sum(omissions.values()), updates=machine.updated,
                weights=dict(zip(actuation.EXPERTS,machine.weights,strict=True)),
                forms=sorted(forms), layouts=sorted(set(maps.values())))


def group_stats(rows):
    by_run = defaultdict(list)
    for r in rows:
        by_run[r["episode"]].append(r)
    metrics = {}
    for name in METHODS:
        values = [score(r,name)["brier"] for r in by_run.values()]
        observed = [v for v in values if v is not None]
        metrics[name] = dict(**score(rows,name), runs=len(observed),
            mean_by_run=statistics.fmean(observed) if observed else None,
            sensitivity={str(t):score(rows,name,t) for t in (.1,.5)})
    return dict(metrics=metrics, later=dict(Counter(x["later"] for x in rows if x["later"])),
                status=dict(Counter(x["status"]for x in rows)))


def analyze(outputs, split):
    first = split["discovery"]
    known_actors = set(chain.from_iterable(outputs[k]["forms"] for k in first))
    known_maps = set(chain.from_iterable(outputs[k]["layouts"] for k in first))
    rows = []
    groups = defaultdict(list)
    seen = set()
    for g in ("discovery","same","other","prior_outside"):
        for stream_name in split[g]:
            for q in outputs[stream_name]["events"]:
                unseen = q["form"] not in known_actors
                novel = None if q["layout"] is None else q["layout"] not in known_maps
                row = dict(**q,episode=stream_name,group=g,new_actor=unseen,new_layout=novel)
                rows.append(row)
                groups[g].append(row)
                groups["all"].append(row)
                if g=="discovery":
                    continue
                groups["after"].append(row)
                if q["prefix"] not in seen:
                    groups["input_prefix_once"].append(row)
                    seen.add(q["prefix"])
                if not q["down"]:
                    groups["without_down"].append(row)
                groups["first" if q["first"] else "known"].append(row)
                if unseen:
                    groups["unseen_actor"].append(row)
                if novel:
                    groups["unseen_layout"].append(row)
                    if unseen:
                        groups["both_unseen"].append(row)
                if novel is None:
                    groups["unknown_layout"].append(row)
    result = {k:group_stats(v) for k,v in groups.items()}
    return rows,result


def process(base,plan):
    q = read(plan)
    validate_shape(q)
    reports,checks = {},{}
    for k,z in sorted(q["source"].items()):
        folder = base/k/"play-0001"
        if set(z["files"]) != {"actions.bin","graph.tsv","steering.tsv"}:
            raise ValueError("unexpected inputs")
        if not all(digest(folder/f)==h for f,h in z["files"].items()):
            raise ValueError("file identity: "+k)
        opening = digest(folder.parent/"opening.dat")
        tape = (folder/"actions.bin").read_bytes()
        entries = list(stream(folder/"steering.tsv",tape))
        out = run_stream(entries, layouts(folder/"graph.tsv"), tape, opening)
        reports[k] = out
        checks[k] = dict(opening=opening,events=len(entries),controls=len(tape)//4)
    rows,summary = analyze(reports,q["groups"])
    desc = {}
    for tag,data in reports.items():
        report = group_stats([r for r in rows if r["episode"]==tag])
        desc[tag] = dict(**checks[tag], **{k:v for k,v in data.items()if k!="events"}, **report)
    sources = {f:digest(Path(__file__).with_name(f)) for f in ("actuation.py","actuation_trace.py","terrain_split.py")}
    results = dict(protocol=digest(plan), methods=sources, samples=desc, groups=summary,
        scope="Seen engineering logs only. A missed takeoff is not a guaranteed lost turn; there are no counterfactual returns.")
    return results,rows


def emit(doc,path):
    if path.exists():
        if read(path) != doc:
            raise ValueError("prior output mismatch")
    else:
        with path.open("x",encoding="utf8") as f:
            json.dump(doc,f,ensure_ascii=False,allow_nan=False,separators=(",",":"),sort_keys=True)


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for field in ("base","plan","report","rows"):
        ap.add_argument(field,type=Path)
    args = ap.parse_args()
    started, cpu = time.perf_counter(),time.process_time()
    result, events = process(args.base,args.plan)
    emit(result,args.report)
    emit(events,args.rows)
    print("runs",len(result["samples"]),"events",len(events),"elapsed",round(time.perf_counter()-started,3),
          "CPU",round(time.process_time()-cpu,3))
