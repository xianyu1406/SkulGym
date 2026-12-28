"""Audit timing of private-commit changes against separately sampled pools.

No trajectory here is generated or continued. Deltas are descriptive brackets
over adjacent records, not proof of an allocation owner, thread or causal lag.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import hashlib
import json

MIB = 1 << 20
SOURCES = ("reserved", "allocated", "managed", "used", "rss")


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def analyze(mark, hz, tolerance=MIB):
    """First close measurement before a new large step. Never search beyond the retained span."""
    if hz <= 0 or tolerance < 0 or mark is None or len(mark["follow"]) > 5:
        raise ValueError("span")
    prev, first = mark["previous"], mark["now"]
    trace = [first, *mark["follow"]]
    if (prev["index"] >= first["index"] or first["index"] != mark["index"]
            or first["index"] // 5 != mark["tick"]):
        raise ValueError("time order")
    result = []
    hit = {k: None for k in SOURCES}
    jump = mark["jump"]
    earlier = prev
    blocked = None
    for offset, r in enumerate(trace):
        if r["index"] != mark["index"] + offset or r["start"] < earlier["end"] or r["end"] < r["start"]:
            raise ValueError("discontinuous samples")
        if (r["initial_high"]<earlier["final_high"] or r["final_high"]<r["initial_high"]
                or min(r[k] for k in SOURCES)<0):
            raise ValueError("invalid counter")
        if offset and (r["flag"] & 2) and blocked is None:
            blocked = offset
        seconds = (r["end"] - first["start"]) / hz
        delta = {k: r[k]-prev[k] for k in (*SOURCES,"before","after")}
        close = [k for k in SOURCES if abs(delta[k]-jump)<=tolerance]
        if blocked is None and not (prev["unstable"] or r["unstable"]):
            for k in close:
                if hit[k] is None:
                    hit[k] = dict(mark=offset, observed_us=seconds*1e6, change_bytes=delta[k])
        result.append(dict(offset=offset, end_us=seconds*1e6, changes=delta, unstable=r["unstable"],
                           interrupted=blocked is not None, close=close))
        earlier = r
    return dict(tick=mark["tick"], phase=mark["part"], mark=mark["index"], jump_bytes=jump,
                peak_bytes=mark["gain"], previous_gap_us=1e6*(first["start"]-prev["start"])/hz,
                previous_unstable=prev["unstable"], tolerance_bytes=tolerance, matching=hit,
                interrupted_at=blocked, coverage=len(trace), follow=result)


def summarize(details):
    return {name:dict(at_initial=sum(v["matching"][name] is not None and
                                      v["matching"][name]["mark"]==0 for v in details),
                      within_window=sum(v["matching"][name] is not None for v in details),
                      n=len(details))
            for name in SOURCES}


def census(root, doc):
    from actor_review import load_actor
    from peak_phase import parse,stat
    from pool_trial import unpack,summarize as reconstruct
    from exception_headings import expanded

    items = []
    for r in doc["rows"]:
        lab = r["label"]
        if not lab.isascii() or not lab.replace("_","").isalnum():
            raise ValueError("label")
        f=root/"实验"/lab/"slot01"
        obs,met=r["data"],r["measurement"]
        traj=load_actor(f)
        t,hz,_,_=traj
        if not met["passed"] or met["frames"]!=len(t["tick"]):
            raise ValueError("time axis")
        phases=f/"peak-intervals.bin"
        if obs["counters"]!=sha(phases):
            raise ValueError("phase identity")
        measured,raw=parse(phases.read_bytes(),met["frames"],hz)
        if stat(raw,traj,hz)!=obs["body"] or measured/hz!=obs["measured"]:
            raise ValueError("phase drift")
        name=f/"pool-samples.bin"
        details=[]
        maximum=None
        if r["arm"]=="observe":
            if sha(name)!=obs["source"]:
                raise ValueError("runtime identity")
            runtime=unpack(name.read_bytes(),raw,hz)
            body=reconstruct(runtime,raw,hz)
            if body!=obs["runtime"]:
                raise ValueError("runtime drift")
            details=[analyze(x,hz) for x in body["large_steps"]]
            if body["max_gain"] is not None:
                maximum=analyze(body["max_gain"],hz)
            repeated={str(k):summarize([analyze(x,hz,k*MIB)for x in body["large_steps"]]) for k in (1,2,4)}
        elif name.exists() or obs["runtime"] is not None:
            raise ValueError("control arm")
        else:
            repeated={}
        log=f/"player.log"
        diagnostics=expanded(log.read_text(encoding="utf8",errors="replace").splitlines())
        paths=[phases,log,*[f/k for k in ("actor.f64","actor.columns","actor.labels","actions.bin","exit.json",
                  "callbacks-000.tsv","actor-config.json","e000/entry.json","e000/latest.json")]]
        if name.exists():
            paths.append(name)
        settings=obs["runtime"]["settings"] if obs["runtime"] else []
        items.append(dict(label=lab,arm=r["arm"],case=r["case"],summary=met,resource=r["resources"],fraction=obs["ratio"],
            settings=settings,clock=hz,high=maximum,extremes=details,counts=repeated,
            files={p.relative_to(f).as_posix():sha(p) for p in paths},exceptions=diagnostics))
    return items


def compute(root, pilot_file, full_file):
    pilot,full=read(pilot_file),read(full_file)
    if not (pilot["extend"] and full["technical"] and full["stage"]=="rooms" and pilot["stage"]=="calibrate"
            and pilot["program"]==full["program"] and pilot["code"]==full["code"]):
        raise ValueError("unverified launch or incompatible programs")
    if not all(x["measurement"]["aligned"] for x in pilot["rows"]):
        raise ValueError("reference")
    tasks=census(root,pilot)+census(root,full)
    if [r["arm"]for r in tasks] != ["control","observe","observe","control","observe","observe"]:
        raise ValueError("measured order")
    jobs=[r["summary"] for r in tasks]
    full_steps=[item for case in tasks[4:] for item in case["extremes"]]
    return dict(source=sha(Path(__file__)),measurements=[sha(pilot_file),sha(full_file)],
                program=full["program"],rows=tasks,room_steps=summarize(full_steps),
                completed=dict(controls=sum(r["frames"] for r in jobs),cpu=sum(r["cpu"] for r in jobs),
                    seconds=sum(r["inclusive"] for r in jobs)),
                partial=full.get("interruption"),
                scope="These are observations of the current private memory and same-process runtime counters. No memory setting or player policy was changed.")


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    for key in ("root","pilot","extended","out"):
        a.add_argument(key,type=Path)
    x=a.parse_args()
    d=compute(x.root,x.pilot,x.extended)
    if x.out.exists():
        if read(x.out)!=d:
            raise ValueError("previous report mismatch")
    else:
        with x.out.open("x",encoding="utf8")as f:
            json.dump(d,f,sort_keys=True,indent=1,allow_nan=False)
    print(d["completed"],d["room_steps"])