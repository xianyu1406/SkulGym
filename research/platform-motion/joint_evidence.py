"""Validate a completed single-game shadow using final controls and actual game callbacks.
No run may train on a contact before a complete, disjoint window is available.
"""
from __future__ import annotations
from collections import Counter,defaultdict,deque
import csv,hashlib,math,statistics,struct
from pathlib import Path


HORIZON=22
HISTORY=32
MODES=("noHistory","defaultMotor","noHazards","frozenTargets","noPrior")
def must(x,label):
    if not x: raise ValueError(label)
def digest(file):
    with file.open("rb") as g:return hashlib.file_digest(g,"sha256").hexdigest()
def table(path):
    with path.open(encoding="utf-8-sig",newline="")as g:
        for i,r in enumerate(csv.DictReader(g,delimiter="\t")):
            must(None not in r and None not in r.values(),(path.name,i,"columns"))
            yield r
def edges(traces,credits,events,frames=HORIZON):
    """Independent chronological reconstruction. A simultaneous first hit is ambiguous."""
    rewards=defaultdict(list)
    for e in events:
        amount=float(e["amount"])
        if math.isfinite(amount)and amount>0 and int(e["victim"])!=0:
            rewards[int(e["tick"])].append(int(e["victim"]))
    history=defaultdict(lambda:deque(maxlen=HISTORY))
    pending=None
    entries=iter(credits);reasons=Counter();n=0;previous=0
    def settle(j,why):
        raw=next(entries,None)
        must(raw is not None,(j,"missing closure"))
        r=pending
        valid=why=="complete"
        landed=valid and r["victim"]==r["actor"]
        expected=dict(**r,settled=j,reason=why,valid=int(valid),landed=int(landed))
        must({k:str(v)for k,v in expected.items()}==raw,(j,"evidence",raw,expected))
        if valid:history[r["form"]].append(int(landed))
        reasons[why]+=1
    for j,d in enumerate(traces):
        t=int(d["tick"]);room=int(d["room"]);form=d["form"];key=int(d["final"])
        good=int(d["valid"]);actor=int(d["actor"])
        must(t==j,(j,"tick"))
        if pending is not None:
            p=pending
            why=None
            if room!=p["room"]:why="room"
            elif form!=p["form"]:why="form"
            elif not good:why="unknown"
            elif j==p["start"]+1:
                p["confirmed"]=int(int(d["held"])==p["issued"])
                if not p["confirmed"]:why="input"
            if why is None and j==p["start"]+frames:why="multiple" if p["ambiguous"] else "complete"
            if why:settle(j,why);pending=None
        past=history[form]
        must(int(d["trials"])==len(past) and int(d["landed"])==sum(past),(j,"label leak or history"))
        arm=bool(pending is None and good and actor and form and not previous&64 and key&64 and not key&~67)
        must(int(d["armed"])==int(arm),(j,"eligibility"))
        if arm:
            n+=1
            pending=dict(start=j,room=room,form=form,actor=actor,issued=key,first=-1,victim=0,before=len(past),hits=sum(past),confirmed=0,ambiguous=0)
        if pending is not None and pending["first"]==-1 and j in rewards:
            pending.update(first=j,victim=rewards[j][0],ambiguous=int(len(set(rewards[j]))>1))
        previous=key
    if pending is not None:settle(len(traces),"end")
    must(next(entries,None)is None and sum(reasons.values())==n,"extra trials")
    return dict(trials=n,why=dict(reasons),recent={k:[sum(v),len(v)]for k,v in history.items() if v})
def distribution(samples):
    x=sorted(samples)
    if not x:return dict(n=0)
    return dict(n=len(x),mean=statistics.fmean(x),median=statistics.median(x),p95=x[math.ceil(.95*len(x))-1],p99=x[math.ceil(.99*len(x))-1],maximum=max(x))
def final_choice(snapshot):
    return "inc" if snapshot["chosen"]==snapshot["selected"] else "joint"
def decision(d):
    prefix=final_choice(d)
    return d["selected"],d[prefix+"Path"],d[prefix+"Mask"]
def shifts(rows):
    data={}
    for mode in MODES:
        count=Counter()
        for r in rows:
            compare=(r[mode+"Id"],r[mode+"Path"],r[mode+"Mask"])
            if compare[0]=="0":count["invalid"]+=1;continue
            old=decision(r);count["paired"]+=1
            count["actor"]+=old[0]!=compare[0];count["path"]+=old[1]!=compare[1];count["first"]+=old[2]!=compare[2]
        data[mode]=dict(count)
    return data
def close(x,y):
    return math.isclose(float(x),float(y),abs_tol=2e-5,rel_tol=1e-5)
def linked(play):
    trace=list(table(play/"joint-coverage.tsv"))
    keys=(play/"actions.bin").read_bytes()
    must(len(keys)==len(trace)*4 and trace,"coverage length")
    for i,(r,live)in enumerate(zip(trace,table(play/"outcomes.tsv"),strict=True)):
        expected=struct.unpack_from("<I",keys,i*4)[0]
        must(int(r["tick"])==int(live["tick"])==i and int(r["final"])==int(live["mask"])==expected,(i,"final input"))
        for a,b in (("actor","actor"),("selected","choice"),("seen","choices"),("fought","fought"),("room","room"),("version","version")):
            must(r[a]==live[b],(i,"action binding",a))
        must(not int(r["capture"])or (i%6==0 and int(r["seen"])and int(r["valid"])),(i,"cadence"))
        for key in ("held","taken","total","dealt","kills","hp","shield","blocked","dialogue","sampled"):
            r[key]=live[key]
    return trace
def audit(play,rebuilt,units):
    play=Path(play);rebuilt=Path(rebuilt);units=Path(units)
    trace=linked(play)
    credit=list(table(play/"joint-strikes.tsv"));events=list(table(play/"impacts.tsv"))
    e=edges(trace,credit,events)
    e["correct_first"]=sum(int(r["landed"])for r in credit)
    samples=list(table(rebuilt))
    must([int(r["tick"])for r in samples]==[int(x["tick"])for x in trace if x["capture"]=="1"],"capture set")
    snapshots={int(r["tick"]):r for r in samples}
    units_by_tick=defaultdict(list)
    for r in table(units):units_by_tick[int(r["tick"])].append(r)
    must(set(units_by_tick)==set(snapshots),"units")
    offsets=Counter()
    for r in table(play/"focus-scores.tsv"):
        i=int(r["tick"])
        if i not in snapshots:continue
        target=units_by_tick[i][offsets[i]];offsets[i]+=1
        must(r["actor"]==target["id"]and r["room"]==target["room"]and r["to"]==target["deck"]and r["hidden"]==target["hidden"],(i,"actor"))
        must(all(close(r[k],target[k])for k in ("x","y","value","gapX","gapY")),(i,"costs and geometry"))
    for t,r in snapshots.items():
        d=trace[t]
        for a,b in (("room","room"),("version","version"),("form","form"),("trials","trials"),("landed","landed"),("chosen","selected"),("choices","seen")):
            must(r[a]==d[b],(t,a))
        must(offsets[t]==len(units_by_tick[t])==int(r["choices"]),(t,"candidate count"))
        must(close(r["hp"],d["hp"])and close(r["shield"],max(0,float(d["shield"]))),(t,"supplies"))
        if t:must(r["prior"]==trace[t-1]["final"],(t,"previous action"))
        if r["valid"]=="1":
            people={v["id"]:v for v in units_by_tick[t]}
            must(len(people)==len(units_by_tick[t])and r["chosen"] in people and r["selected"]in people,(t,"actor identity"))
            must(r["incId"]==r["chosen"]and r["nominal"]==r["jointId"],(t,"winner"))
            if r["chosen"]!=r["selected"]:
                must(r["stable"]=="1"and r["jointId"]==r["selected"]and r["jointLethal"]=="0"and r["jointUnpriced"]=="0"and
                     float(r["jointRisk"])<=float(r["incRisk"])and int(r["jointClipped"])<=int(r["incClipped"])and people[r["selected"]]["hidden"]=="0",(t,"safety"))
    valid=[r for r in samples if r["valid"]=="1"]
    eligible=[r for r in valid if int(r["choices"])>1]
    proposed=[r for r in eligible if r["chosen"]!=r["selected"]]
    work=[int(r["work"])*1e6/int(r["hz"])for r in trace]
    files=[play/k for k in ("actions.bin","impacts.tsv","outcomes.tsv","focus-scores.tsv","joint-inputs.bin","joint-coverage.tsv","joint-strikes.tsv")]+[rebuilt,units]
    return dict(bindings={f.name:digest(f) for f in files},code=digest(Path(__file__)),n=len(trace),
        counts=dict(Counter(r["reason"] for r in trace)),strike=e,captured=len(samples),valid=len(valid),hazards=sum(int(r["danger"])>0 for r in valid),
        contests=len(eligible),changes=len(proposed),different_direction=sum(r["jointMask"]!=r["incMask"] for r in proposed),
        unstable=sum(r["stable"]=="0"for r in eligible),price_sensitive=sum(r["attackMask"]!=r[final_choice(r)+"Mask"]for r in valid),
        timing=distribution([float(r["solve_us"])for r in samples]),observer_partial_us=distribution(work),
        ablation=shifts(valid),competitive=shifts(eligible),scope="Shadow proposals and same-input ablations, no intervention or counterfactual score.")
