"""Ordered witnesses for operations created by real bundle API calls. No requested contents."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import struct
import sys

import numpy as np
import bundle_trial
import peak_phase
from engine_run import envroot,here,must,sha,save,read,slug
from build_probe import before,after

FILES=("async_trial.py","bundle_trial.py","support/AsyncReceipt.cs.in","allocation_stage.py",*bundle_trial.FILES)
ENVIRONMENT=(*bundle_trial.ENVIRONMENT,"LAB_ASYNC_RECEIPTS")
TARGETS=(*bundle_trial.TARGETS,"AsyncReceipt.cs")
HEADER=struct.Struct("<8sqqqqiiiiii")
ITEM=struct.Struct("<iiiiiiqqq")
MIB=2**20


def edit(src):
    changes=bundle_trial.edit(src)
    code=changes["PoolSample.cs"].decode("utf8")
    code=after(code,"BeginContainers();","AsyncReceipt.Start();")
    code=before(code,"FinishContainers(selection.Next);","AsyncReceipt.Finish();")
    changes["PoolSample.cs"]=code.encode("utf8")
    agent=changes["AgentLink.cs"].decode("utf8")
    agent=after(agent,"ActiveAttacks.Install(patches);","AsyncReceipt.Install(patches);")
    changes["AgentLink.cs"]=agent.encode("utf8")
    changes["AsyncReceipt.cs"]=(here/"support/AsyncReceipt.cs.in").read_bytes()
    return changes


def deploy(name):
    import player_overlay
    player_overlay.deploy(name)
    dest=envroot("SKUL_EVIDENCE")/"work"/slug(name)
    file=dest/"player_overlay.py"
    must(sha(file)==sha(here/file.name),"fresh overlay")
    code=before(file.read_text("utf8"),"    elif mode=='motor':",
                "    elif mode=='requests':\n        import async_trial as impl\n")
    file.write_text(code,encoding="utf8",newline="\n")
    save(dest/"request-seal.json",dict(base=sha(here/file.name),derived=sha(file),method=sha(Path(__file__))))


def inputs(e,tag,stage,prior,write):
    meta=read(here/"request-seal.json")
    must(meta["derived"]==sha(here/"player_overlay.py")and meta["method"]==sha(Path(__file__)),"configuration")
    missing=e/"核验/signalpilot28_signals.json"
    q=read(missing)
    must(q["technical"]and not q["extend"] and q["rows"][0]["data"]["signals"]["events"]==0,"previous negative control")
    evidence=dict(scope=sha(next((e/"方法").glob("248-*"))),previous=sha(missing))
    if stage=="calibrate" and prior is None:
        return [("tree",6000,"observe"),("tree",6000,"control"),("hero",12000,"control"),("hero",12000,"observe")],evidence
    must(prior and stage in ("visibility","rooms"),"phase")
    f=e/"核验"/(slug(prior)+"_requests.json")
    history=read(f)
    required="calibrate"if stage=="visibility"else"visibility"
    must(history["stage"]==required and history["technical"]and history["extend"],"gate")
    evidence["prior"]=sha(f)
    if stage=="visibility":
        return [("castle",12000,"observe")],evidence
    return [("castle",36000,"observe"),("mirror",36000,"observe")],evidence


def switches(s,r,e):
    if s["prior"]:
        reference=read(e/"核验"/(slug(s["prior"])+"_requests.json"))
        must(reference["program"]==s["program"]and reference["code"]==s["methods"],"same binary")
    must(r["variant"]in("control","observe"),"arm")
    return dict(LAB_POOL_SAMPLE="observe",LAB_PEAK_PHASE="observe",LAB_CONTAINER_WINDOW="observe",
                LAB_ASYNC_RECEIPTS=r["variant"])


def decode(blob,frequency,arm):
    must(len(blob)>=HEADER.size,"header")
    magic,hz,start,end,spent,surfaces,control,thread,count,lost,fault=HEADER.unpack_from(blob)
    must(magic==b"SGLOAD02"and hz==frequency>0 and 0<start<=end and spent>=0,"clock")
    must(surfaces==4 and control==int(arm=="control") and thread>0 and not lost and not fault,"capture faults")
    must(0<=count<=8192 and (not control or not count) and len(blob)==HEADER.size+ITEM.size*count,"size")
    last=start;rows=[]
    for i,(kind,who,done_by,removed,aliases,methods,a,b,c)in enumerate(ITEM.iter_unpack(memoryview(blob)[HEADER.size:])):
        must(1<=kind<=4 and who==thread and start<=a<=b<=end and b>=last,"order")
        must(aliases>=0 and 1<=methods<=15 and methods&(1<<(kind-1)) and methods.bit_count()<=aliases+1,"identity")
        must((b<=c<=end and done_by>0 and removed==0)or(c==0 and done_by==0 and removed in (1,2)),"notification")
        rows.append(dict(id=i,kind=kind,enter=a,returned=b,callback=c or None,detached=removed,
                         off_thread=bool(c and done_by!=thread),aliases=aliases,methods=methods))
        last=b
    return rows,dict(entered=start,ended=end,seconds=spent/hz,submitted=count,notified=sum(bool(r["callback"])for r in rows),
             expired=sum(r["detached"]==2 for r in rows),pending=sum(r["detached"]>0 for r in rows),
             nested_aliases=sum(r["aliases"]for r in rows),off_thread=sum(r["off_thread"]for r in rows),
             methods=dict(Counter(r["kind"]for r in rows)))


def investigate(requests,raw,hz,stop):
    when=raw["wall"];n=len(when)
    must(n>1 and np.all(when[1:]>=when[:-1])and int(when[-1])<=stop,"record coverage")
    # Count a slot as in flight only when the return is already observable.
    # Include right-censored requests in the at-risk set.
    left=np.array([x["returned"]for x in requests],dtype=np.int64)
    right=np.array([x["callback"]or stop for x in requests],dtype=np.int64)
    differences=np.zeros(n+1,dtype=np.int64)
    np.add.at(differences,np.searchsorted(when,left),1)
    np.add.at(differences,np.searchsorted(when,right),-1)
    live=np.cumsum(differences)[:-1]
    must(np.all(live>=0),"negative activity")
    changes=np.diff(raw["private"].astype(np.int64))
    events=[]
    for i in np.flatnonzero(np.abs(changes)>=32*MIB):
        j=int(i);a=int(when[i]);b=int(when[i+1])
        pending=[z for z in requests if z["returned"]<=a<(z["callback"]or stop)]
        around=[z for z in requests if z["enter"]<=b and (z["callback"]or stop)>a]
        must(len(pending)==live[i],"crosscheck at jump")
        events.append(dict(mark=j+1,tick=(j+1)//5,change=int(changes[i]),active_at_prior=len(pending),
                           adjacent=[z["id"] for z in around],prior=[z["id"]for z in pending],
                           age_ms=[(a-z["returned"])*1000/hz for z in pending]))
    groups={}
    for name,mask in (("motion_32",np.abs(changes)>=32*MIB),("increase_64",changes>=64*MIB),("rest",np.abs(changes)<32*MIB)):
        t=live[:-1][mask]
        groups[name]=dict(n=len(t),pending=int((t>0).sum()),largest=int(t.max(initial=0)))
    return dict(signal=events,windows=groups,pending_peak=int(live.max(initial=0)),
          submitted_ms=sum((q["returned"]-q["enter"])*1000/hz for q in requests),
          exposed_ms=sum((q["callback"]-q["returned"])*1000/hz for q in requests if q["callback"] is not None))


def measure(v,folder,actor,q):
    base=bundle_trial.measure(dict(v,variant="observe"),folder,actor,q)
    f=folder/"async-requests.bin"
    requests,header=decode(f.read_bytes(),actor[1],v["variant"])
    _,raw=peak_phase.parse((folder/"peak-intervals.bin").read_bytes(),len(actor[0]["tick"]),actor[1])
    analysis=investigate(requests,raw,actor[1],header["ended"])
    cost=base["ratio"]+header["seconds"]/(float(actor[0]["end"][-1])/actor[1])
    return dict(**base,async_source=sha(f),receipts=header,analysis=analysis,observed_fraction=cost,
                last_room=int(max(actor[0]["room"])))


def conclude(e,q,rows):
    layer=q["stage"]
    want=dict(calibrate=["observe","control","control","observe"],visibility=["observe"],rooms=["observe","observe"])
    must([r["arm"]for r in rows]==want[layer],"assignment")
    for r in rows:r["data"]["external_difference"]=r["resources"]["peak_private"]-r["data"]["body"]["peak"]
    ok=all(z["data"]["observed_fraction"]<.05 and abs(z["data"]["external_difference"])<=32
           and z["data"]["bundles"]["usable"]and not z["data"]["receipts"]["off_thread"] for z in rows)
    if layer=="calibrate":ok=ok and all(z["measurement"]["aligned"]for z in rows)
    if layer=="visibility":ok=ok and rows[0]["data"]["receipts"]["notified"]>0 and rows[0]["data"]["last_room"]>=3
    return dict(extend=bool(ok and layer!="rooms"),reliable=bool(ok),
            scope="Observation of the four inspected managed overloads, not all asynchronous work or physical IO.")


if __name__=="__main__":
    if sys.argv[1:] and sys.argv[1]=="deploy":
        deploy(sys.argv[2])
    else:raise SystemExit("Run through the staged overlay driver.")
