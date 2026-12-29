"""Verification for disjoint in-game randomized excursions and decision-layer handoffs."""
from __future__ import annotations

from collections import Counter
import base64
import hashlib
import statistics
from struct import iter_unpack

from nomination import bind,require
from joint_binary import read_tape
from joint_evidence import table,digest
from air_handover import FULL

MISSING=-(1<<31)
GAP=120
MOVE=59
STAGES=("core","clearance","recovery","protect","retime","resolve","instant","passage","finish","spend","contact")


def allocation(tape,ticks,actions,limit=24000):
    raw=base64.b64decode(tape,validate=True)
    require(len(raw)==32 and base64.b64encode(raw).decode("ascii")==tape,"random sequence")
    index=0;cutoff=0;last=-1
    for (t,offered),r in zip(ticks,actions,strict=True):
        require(last<t<limit and int(r["tick"])==t and int(r["different"])==int(offered),"offers")
        last=t
        possible=bool(offered and t>=cutoff and t+GAP<limit)
        arm=place=-1
        if possible:
            place=index
            arm=raw[index//8]>>(index%8)&1
            cutoff=t+GAP;index+=1
        require(tuple(int(r[k])for k in ("eligible","index","arm","next"))==(int(possible),place,arm,cutoff),"timing or assignment")
        yield t,arm,place


def trace_row(i,state,raw,key):
    r={k:int(v)for k,v in raw.items()}
    require(r["tick"]==int(state["tick"])==i and r["room"]==int(state["room"]),"timeline")
    require(r["issued"]==key==int(state["mask"]),"key delivery")
    require(all(r[k]!=MISSING for k in ("core","passage","finish","spend")),"missing stage")
    require(all(r[k]==MISSING or 0<=r[k]<16384 for k in STAGES),"key range")
    require((r["navCount"]==0)==(r["nav"]==MISSING) and (r["fights"]==0)==(r["fight"]==MISSING),"missing source")
    require(r["fights"]>=0 and bool(r["fights"])==bool(int(state["fought"])),"fight binding")
    parts=[r[k]!=MISSING for k in ("recovery","protect","retime","resolve")]
    require(len(set(parts))==1 and not(parts[0]and r["instant"]!=MISSING),"defense order")
    seq=[(key,r[key])for key in STAGES if r[key]!=MISSING]
    require(seq[-1][1]==r["issued"],"unexplained rewrite")
    return r


def provenance(stage,proposal):
    # A raw pathfinder result may have been requested separately. Showing
    # its last value does not prove it was bound to a particular attack.
    path=[(name,stage[name])for name in ("fight",*STAGES)if stage[name]!=MISSING]
    require(bool(path),"no decision")
    motion=[(k,v&MOVE)for k,v in path]
    replacements=[k for (_,a),(k,b)in zip(motion,motion[1:])if a!=b]
    any_change=[k for (_,a),(k,b)in zip(path,path[1:])if a!=b]
    initial=motion[0][1];final=stage["issued"]&MOVE
    kind=("not_fought"if not stage["fights"]else "preserved"if initial==proposal==final else
          "overridden"if initial==proposal else "converged"if final==proposal else "different_at_source")
    return dict(stage=kind,raw=initial,last=final,action_changes=any_change,motion_changes=replacements,
        later_change=bool(replacements),nav=stage["nav"]if stage["navCount"]else None,
        calls=stage["navCount"],navigation_agrees=bool(stage["navCount"]and (stage["nav"]&MOVE)==proposal))


def source_trace(play,prices,assignment):
    require((play/"nomination-mode.txt").read_text("utf-8-sig").strip()=="local","arm")
    states=list(table(play/"outcomes.tsv"))
    keys=[v[0]for v in iter_unpack("<I",(play/"actions.bin").read_bytes())]
    stages=[trace_row(i,state,record,key)for i,(state,record,key)in
        enumerate(zip(states,table(play/"key-stages.tsv"),keys,strict=True))]
    rows=list(table(play/"nomination.tsv"))
    timeline=[(int(r["tick"]),r["baseId"]!=r["proposedId"])for r in rows]
    draws=allocation(assignment,timeline,table(play/"assignment.tsv"))
    eligible=[];offers=[];all_count=Counter()
    for entry,item,cost,action in zip(rows,read_tape(play/"joint-inputs.bin"),table(prices),draws,strict=True):
        t,arm,place=action
        require(entry["mode"]=="local"and t==item["t"],"registered")
        mode="bounded"if arm==1 else "control"
        record=bind(item,dict(entry,mode=mode),cost,states[t],mode)
        if not record["differs"]:continue
        known=provenance(stages[t],record["forecast"])
        all_count[known["stage"]]+=1
        intact=t+1<len(states)and int(states[t+1]["held"])==keys[t]and int(states[t+1]["sampled"])==FULL
        event=dict(**record,index=place,assignment=arm,readback=intact,
            realized=bool(intact and record["fought"] and record["actor"]==record["intent"]),
            layer=known,foes=[u["id"]for u in item["units"]],health=item["life"]["hp"],
            options=len(item["units"]),threats=len(item["risks"]),entry_mask=keys[t])
        offers.append(event)
        if arm>=0:eligible.append(event)
    require(all(b["t"]>=a["t"]+GAP for a,b in zip(eligible,eligible[1:])),"overlap")
    available={int(x["tick"])for x in table(play/"steering.tsv")}
    jump={i for i,key in enumerate(keys)if key&16}
    require(jump<=available and all(t+1 in available for t in jump if t+1<len(keys)),"jump response")
    require(all(all(j in available for j in range(x["t"],min(len(keys),x["t"]+121)))for x in offers),"offer response")
    return dict(n=len(states),listed=len(rows),opportunities=len(offers),trials=eligible,events=offers,jumps=len(jump),
         stages=dict(all_count),token=hashlib.sha256(assignment.encode("ascii")).hexdigest(),prices=digest(prices),
         files={f:digest(play/f)for f in ("assignment.tsv","nomination-mode.txt","nomination.tsv","key-stages.tsv","joint-inputs.bin",
           "actions.bin","outcomes.tsv","steering.tsv","impacts.tsv")})

def follow(signal,states,hits,final,terminal):
    start=signal["t"];origin=states[start];room=origin["room"]
    short=None;incumbent=alternate=first=None;received=0.;incoming=0.;attacks=dashes=turns=back=0
    high=0;exit_time=0;dead=False
    valid=True;reason="complete";victims=[];prior=0;pose_changes=0;support_target=origin["actor"]
    for i in range(1,GAP+1):
        j=start+i-1
        if j>=len(states):valid=False;reason="unobserved";break
        a=states[j]
        if a["sampled"]!=FULL:valid=False;reason="unsampled";break
        if j+1<len(states):
            b=states[j+1]
            if b["sampled"]!=FULL or b["held"]!=a["mask"]:valid=False;reason="unread";break
        elif terminal in ("death","victory"):
            b=final
        else:
            valid=False;reason="end";break
        high=i
        batch=[(k,v)for k,v in hits.get(j,())if k and v>0]
        credited={k for k,v in batch}
        received+=sum(v for k,v in batch)
        attacks+=int(bool(a["mask"]&448));dashes+=int(bool(a["mask"]&32))
        direction=a["mask"]&3
        if direction in (1,2):
            turns+=int(prior!=0 and direction!=prior);prior=direction
        incoming=b["taken"]-origin["taken"]
        if not exit_time and a["room"]==room:
            seen=credited.intersection(signal["foes"])
            if first is None and seen:first=i;victims=sorted(seen)
            if incumbent is None and signal["base"]in seen:incumbent=i
            if alternate is None and signal["proposal"]in seen:alternate=i
            if b.get("fought")and b["room"]==room and b["actor"]!=support_target:
                if b["actor"]==signal["base"]and support_target!=signal["base"]:back+=1
                support_target=b["actor"];pose_changes+=1
        if b["room"]!=room and not exit_time:exit_time=i
        if b["hp"]<=0:dead=True
        if i==22:short=dict(incoming=incoming,credited=received,dash=dashes,attack=attacks)
        if j+1==len(states):
            reason=terminal;dead=dead or terminal=="death";break
    primary=1 if first is not None and first<=22 else 0 if high>=22 or exit_time or dead or reason=="victory"else None
    assigned=alternate if signal["assignment"]==1 else incumbent
    complete=valid and (high==GAP or reason in ("death","victory"))
    return dict(primary=primary,closed=complete,frames=high,stop=reason,hurt=incoming if complete else None,partial_harm=incoming,
        credited=received if complete else None,partial_credit=received,attack=attacks,dash=dashes,turns=turns,exit_at=exit_time,
        dead=dead,short=short,first=first,victims=victims,target_first=assigned,old_first=incumbent,new_first=alternate,
        actor_changes=pose_changes,back_to_old=back)


def stats(trials):
    n=len(trials);out=dict(n=n)
    for arm in (0,1):
        seq=[v for v in trials if v["assignment"]==arm]
        settled=[v for v in seq if v["outcome"]["closed"]]
        observed=[v["outcome"]["primary"]for v in seq if v["outcome"]["primary"]is not None]
        z=dict(n=len(seq),readback=sum(q["readback"]for q in seq),used=sum(q["realized"]for q in seq),
            yes=sum(observed),unknown=len(seq)-len(observed),rate=statistics.fmean(observed)if observed else None,
            closed=len(settled),deaths=sum(x["outcome"]["dead"]for x in seq),exits=sum(bool(x["outcome"]["exit_at"])for x in seq),
            stages=dict(Counter(x["layer"]["stage"]for x in seq)),eligible_attacks=sum(bool(r["entry_mask"]&448)for r in seq))
        for k in ("credited","hurt","attack","dash","turns","actor_changes","back_to_old"):
            z[k]=sum(v["outcome"][k]for v in settled)
        z["matched_early"]=sum(x["outcome"]["target_first"]is not None and x["outcome"]["target_first"]<=22 for x in seq)
        out[str(arm)]=z
    known=[r for r in trials if r["outcome"]["primary"]is not None]
    score=sum((2*r["assignment"]-1)*(2*r["outcome"]["primary"]-1)for r in known)
    miss=n-len(known)
    out["effect_bounds"]=[(score-miss)/n,(score+miss)/n] if n else None
    out["raw_difference"]=out["1"]["rate"]-out["0"]["rate"]if min((len(known),out["1"]["n"]-out["1"]["unknown"],out["0"]["n"]-out["0"]["unknown"]))>0 else None
    return out
