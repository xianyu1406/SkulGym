"""Cross-check managed asynchronous event order and loaded-container observations."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import struct
import sys

import numpy as np
import bundle_trial
import peak_phase
from build_probe import before,after
from engine_run import envroot,here,must,sha,save,read,slug

FILES=("resource_window.py","bundle_trial.py","support/ResourceWindow.cs.in",
       "allocation_stage.py",*bundle_trial.FILES)
ENVIRONMENT=(*bundle_trial.ENVIRONMENT,"LAB_RESOURCE_SIGNALS")
TARGETS=(*bundle_trial.TARGETS,"ResourceWindow.cs")
MIB=1<<20
HEADER=struct.Struct("<8sqqqqiiiiii")
EVENT=struct.Struct("<qiiiii")


def edit(src):
    changes=bundle_trial.edit(src)
    code=changes["PoolSample.cs"].decode("utf8")
    code=after(code,"BeginContainers();","StartSignals();")
    code=before(code,"FinishContainers(selection.Next);","EndSignals();")
    changes["PoolSample.cs"]=code.encode("utf8")
    changes["ResourceWindow.cs"]=(here/"support/ResourceWindow.cs.in").read_bytes()
    return changes


def deploy(name):
    import player_overlay
    player_overlay.deploy(name)
    where=envroot("SKUL_EVIDENCE")/"work"/slug(name)
    file=where/"player_overlay.py"
    must(sha(file)==sha(here/file.name),"clean starting point")
    code=before(file.read_text("utf8"),"    elif mode=='motor':",
                "    elif mode=='signals':\n        import resource_window as impl\n")
    file.write_text(code,encoding="utf8",newline="\n")
    save(where/"signal-source.json",dict(base=sha(here/file.name),derived=sha(file),method=sha(Path(__file__))))


def inputs(e,tag,stage,prior,write):
    m=read(here/"signal-source.json")
    must(m["derived"]==sha(here/"player_overlay.py")and m["method"]==sha(Path(__file__)),"measuring code")
    baseline=e/"核验/bundlemove28_containers.json"
    probe=e/"核验/bundlecal28_containers.json"
    settings=envroot("SKUL_LAB")/"content/Skul_Data/StreamingAssets/aa/settings.json"
    expected=read(e/"基准/installation.json")["files"]["Skul_Data/StreamingAssets/aa/settings.json"]
    must(read(baseline)["technical"] and read(probe)["extend"] and sha(settings)==expected["sha"]
         and read(settings)["m_ProfileEvents"] is False,"profile settings")
    evidence=dict(scope=sha(next((e/"方法").glob("246-*"))),base=sha(baseline),control=sha(probe),settings=sha(settings))
    if stage=="calibrate" and prior is None:
        return [("hero",12000,"control"),("hero",12000,"observe"),("tree",6000,"observe"),("tree",6000,"control")],evidence
    must(prior and stage in ("visibility","rooms"),"tier")
    p=e/"核验"/(slug(prior)+"_signals.json")
    basis=read(p)
    wanted="calibrate" if stage=="visibility" else "visibility"
    must(basis["stage"]==wanted and basis["technical"]and basis["extend"],"eligibility")
    evidence["prior"]=sha(p)
    if stage=="visibility":
        return [("castle",12000,"observe")],evidence
    return [("mirror",36000,"observe"),("castle",36000,"observe")],evidence


def switches(s,r,e):
    if s["prior"]:
        base=read(e/"核验"/(slug(s["prior"])+"_signals.json"))
        must(base["program"]==s["program"] and base["code"]==s["methods"],"same observer")
    must(r["variant"] in ("control","observe"),"registered condition")
    return dict(LAB_PEAK_PHASE="observe",LAB_POOL_SAMPLE="observe",LAB_CONTAINER_WINDOW="observe",
                LAB_RESOURCE_SIGNALS=r["variant"])


def decode(blob,hz,live):
    must(len(blob)>=HEADER.size, "header")
    magic,f,start,end,cost,main,registered,retired,n,lost,faults=HEADER.unpack_from(blob,0)
    must(magic==b"SGASYN01" and hz==f and f>0 and 0<start<=end and cost>=0 and main>0,"event timing")
    must(registered==retired==int(live) and 0<=n<=32768 and not lost and not faults,"registration or dropped events")
    must((live or n==0) and len(blob)==HEADER.size+n*EVENT.size,"event count")
    entries=[]
    t=start
    for i,(time,signal,key,valid,group,thread) in enumerate(EVENT.iter_unpack(memoryview(blob)[HEADER.size:])):
        must(t<=time<=end and 1<=signal<=6 and valid in (0,1) and 0<=group<=6 and thread>0, "callback order")
        entries.append(dict(i=i,time=time,kind=signal,key=key,valid=bool(valid),category=group,main=thread==main))
        t=time
    return entries,dict(attached=registered,detached=retired,start=start,end=end,events=n,seconds=cost/f,off_main=sum(not e["main"]for e in entries))


def links(rows):
    # A process-local handle hash is not a global object ID. Ambiguous or
    # overlapping generations never become a successful match.
    current={};bad=set();pending=Counter();pairs=[];misc=Counter()
    for r in rows:
        event,token=r["kind"],r["key"]
        if not r["valid"] or not token:
            misc["invalid"]+=1
            continue
        if token in bad:
            misc["ambiguous"]+=1
            continue
        if event==1:
            if token in current:
                bad.add(token);current.pop(token);misc["overlap"]+=1
            else:
                current[token]=r
        elif event in (2,3,4):
            if token not in current:
                misc["without_observed_start_"+str(event)]+=1
                continue
            a=current.pop(token)
            if event!=2:
                misc["failed_or_destroyed"]+=1
            elif a["category"] and r["category"] and a["category"]!=r["category"]:
                misc["different_type"]+=1
            else:
                pairs.append(dict(begin=a["time"],end=r["time"],category=a["category"] or r["category"],
                                start=a["i"],finish=r["i"]))
    for r in current.values():pending[r["category"]]+=1
    return pairs,dict(ambiguous_keys=len(bad),unresolved=dict(pending),other=dict(misc))


def compare(entries,raw,hz):
    pairs,unmatched=links(entries)
    start=raw["wall"][0];finish=raw["wall"][-1]
    marks=np.flatnonzero(np.abs(np.diff(raw["private"].astype("<i8")))>=32*MIB)+1
    def at(t):
        return [r for r in pairs if r["begin"]<=t<r["end"]]
    events=[]
    for j in marks:
        when=int(raw["wall"][j]);before=int(raw["wall"][j-1])
        around=[r for r in pairs if r["begin"]<=when and before<r["end"]]
        events.append(dict(mark=int(j),tick=int(j//5),when=when,
           rise=int(raw["private"][j])-int(raw["private"][j-1]),active=len(at(when)),intersects=len(around),
           types=dict(Counter(p["category"]for p in around)),ids=[r["start"]for r in around]))
    left=np.array([max(start,p["begin"]) for p in pairs],dtype=np.int64)
    right=np.array([min(finish,p["end"]) for p in pairs],dtype=np.int64)
    keep=left<right
    # A difference array gives the population of samples under a completed
    # event span without treating per-step observations as independent.
    values=np.zeros(len(raw)+1,dtype=np.int64)
    np.add.at(values,np.searchsorted(raw["wall"],left[keep]),1)
    np.add.at(values,np.searchsorted(raw["wall"],right[keep]),-1)
    known=np.cumsum(values)[:-1]>0
    return dict(types=dict(Counter(r["kind"]for r in entries)),pairs=len(pairs),unmatched=unmatched,
        by_type=dict(Counter(r["category"]for r in pairs)),interval_ms=sum(p["end"]-p["begin"] for p in pairs)*1000/hz,
        peak_markers=events,covered=int(known.sum()),denominator=len(raw),
        other_covered=int(known.sum())-sum(e["active"]>0 for e in events),other_total=len(raw)-len(events),
        scope="Duration sum can overlap. Counts require observed endpoints in a single process.")


def measure(v,folder,actor,q):
    active=v["variant"]=="observe"
    data=bundle_trial.measure(dict(v,variant="observe"),folder,actor,q)
    f=folder/"resource-events.bin"
    entries,meta=decode(f.read_bytes(),actor[1],active)
    _,raw=peak_phase.parse((folder/"peak-intervals.bin").read_bytes(),len(actor[0]["tick"]),actor[1])
    stats=compare(entries,raw,actor[1])
    ratio=data["ratio"]+meta["seconds"]/(float(actor[0]["end"][-1])/actor[1])
    return dict(**data,signals=meta,analysis=stats,signal_source=sha(f),accounted=ratio,
                last_room=int(max(actor[0]["room"])))


def conclude(e,q,rows):
    layer=q["stage"]
    expected=dict(calibrate=["control","observe","observe","control"],visibility=["observe"],rooms=["observe","observe"])
    must([r["arm"]for r in rows]==expected[layer],"allocation")
    for r in rows:
        r["data"]["external_difference"]=r["resources"]["peak_private"]-r["data"]["body"]["peak"]
    good=all(r["data"]["accounted"]<.05 and abs(r["data"]["external_difference"])<=32
          and r["data"]["bundles"]["usable"] for r in rows)
    if layer=="calibrate":
        good=good and all(r["measurement"]["aligned"]for r in rows)
    if layer=="visibility":
        good=good and rows[0]["data"]["analysis"]["pairs"]>0 and rows[0]["data"]["last_room"]>=3
    return dict(extend=bool(good and layer!="rooms"),reliable=bool(good),scope="No control or settings changes. Absence of callbacks does not prove absence of loads.")


if __name__=="__main__":
    if sys.argv[1:] and sys.argv[1]=="deploy":
        deploy(sys.argv[2])
    else:
        raise SystemExit("Use the registered player_overlay driver")
