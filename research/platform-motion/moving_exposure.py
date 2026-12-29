"""Trace continuously sampled moving rectangles and charges of a defensive resource.

Past overlap with the stationary start position is a geometric diagnostic,
not a branch replay or a label that a dash was definitely necessary.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from pathlib import Path
import json,math

from threat_stream import stream,bits,receipts,require
from visible_motion import box_projection,at_point
from movement_inputs import inputs
from injury_windows import effects
from threat_outcomes import receiver
from cooldown_receipts import read_access,on
from joint_evidence import distribution


def touches(box,body):
    l,b,r,t=box[2:6]
    return abs(.5*(l+r)-body["x0"]) <= .5*(r-l)+body["width"] and b<=body["y0"]+body["height"]and t>=body["y0"]


def horizon(row):
    all_boxes=set();moving=set();active=set();shared=None
    gaps={}
    for k in range(1,7):
        if shared is None and any(at_point(u,k,row)for u in row["risk"]):shared=k
        for box in row["box"]:
            if not at_point(box_projection(box),k,row):continue
            key=box[0]
            all_boxes.add(key)
            gaps.setdefault(key,k)
            if abs(box[6])+abs(box[7])>1.e-6:moving.add(key)
            if box[-1]:active.add(key)
    return dict(boxes=sorted(all_boxes),active=sorted(active),moving=sorted(moving),
                shared=shared,near=min(gaps.values())if gaps else None)


def segments(rows):
    spans=[];runs=[];visible={};seen=set();contact={}
    prior=-2;room=None;matrix={}
    row_index=defaultdict(list);incidents=defaultdict(list)
    for r in rows:
        t=r["t"]
        if r["room"]!=room or prior+1!=t:
            visible={};contact={};matrix={};seen=set()
        track={};impact={};tracker={}
        for b in r["box"]:
            key=b[0]
            if key not in visible or spans[visible[key]]["source"]!=r["source"]:
                index=len(spans)
                spans.append(dict(room=r["room"],entity=key,start=t,end=t,reappearance=key in seen,
                                  initial_active=bool(b[-1]),source=r["source"],count=0,velocity_errors=[]))
                seen.add(key)
            else:
                index=visible[key];old=matrix[key]
                dx=(b[2]+b[4]-old[2]-old[4])*.5
                dy=(b[3]+b[5]-old[3]-old[5])*.5
                if math.hypot(old[6],old[7])>1e-6:
                    spans[index]["velocity_errors"].append(math.hypot(dx-old[6],dy-old[7]))
            span=spans[index];span["end"]=t
            row_index[t].append(index);track[key]=index;tracker[key]=b
            if not b[-1]:
                continue
            if key not in contact or runs[contact[key]]["track"]!=index:
                run=len(runs)
                runs.append(dict(track=index,room=r["room"],source=r["source"],entity=key,start=t,end=t,
                           at_open=span["start"]==t,samples=[],touches=[],unguarded=[]))
                span["count"]+=1
            else:run=contact[key]
            entry=runs[run];entry["end"]=t
            possible=bits(r,"valid")and touches(b,r)
            if possible:
                entry["touches"].append(t)
                if not bits(r,"evading")and not bits(r,"invulnerable"):entry["unguarded"].append(t)
            entry["samples"].append(b)
            incidents[t].append(run);impact[key]=run
        room=r["room"];prior=t;visible=track;contact=impact;matrix=tracker
    for s in spans:s["motion"]=distribution(s.pop("velocity_errors"))
    return spans,runs,incidents,row_index


def jump(rows,t):
    return bool(rows[t]["key"]&32 and not rows[t]["held"]&32)


def local(rows,access,t,runs,incidents,row_index,damage,steps=60):
    origin=rows[t];room=origin["room"];opening=origin["source"]
    f=horizon(origin)
    signal=bool(origin["moving"]&2);other=bool(origin["moving"]&4)
    first=next((k for k in range(max(0,t-6),t+1)if rows[k]["room"]==room and rows[k]["moving"]&2),None)
    classes=defaultdict(list);evade=[];old_active=[];hits=[];present=[];next_press=None
    next_ready=None;swap=None;onset=None;ack=False;stopped=None
    exposure=steps;missed=False
    tracks=set(row_index.get(t,[]))
    for age in range(0,steps+1):
        j=t+age
        if j>=len(rows)or rows[j]["room"]!=room:
            exposure=age-1
            break
        if age:
            if rows[j]["sampled"]!=262143 or rows[j]["held"]!=rows[j-1]["key"]:
                missed=True;exposure=age-1;break
            if age==1:ack=True
            if jump(rows,j) and next_press is None:next_press=age
            if bits(rows[j],"evading"):evade.append(age)
            if onset is None and age<=7 and not bits(rows[j-1],"evading")and bits(rows[j],"evading"):
                onset=age
            if onset is not None and stopped is None and not bits(rows[j],"evading"):
                stopped=age
            if next_ready is None and not bits(rows[j],"evading") and not rows[j]["held"]&32 and on(access[j],"ready")and bits(rows[j],"valid"):
                next_ready=age
            if swap is None and on(access[j],"swap")and not rows[j]["held"]&512 and bits(rows[j],"valid"):swap=age
            hits.extend([dict(lead=age,amount=d["amount"],owner=d["owner"],shot=d["shot"],link=d["attribution"],
                         potential_source=bool(d["owner"]and d["owner"]==opening and not d["shot"]))for d in damage.get(j,[])])
        if row_index.get(j):present.append(age)
        for run in incidents.get(j,[]):
            evt=runs[run];box=evt["samples"][j-evt["start"]]
            active_here=evt["track"]in tracks
            held=touches(box,origin)
            reached=j in evt["touches"]
            classes[run].append((age,active_here,held,reached))
            if not age:old_active.append(run)
    phase=[]
    for run,windows in classes.items():
        a=runs[run]
        phase.append(dict(run=run,source=a["source"],track=a["track"],id=a["entity"],
           start=a["start"]-t,end_observed=windows[-1][0],visible_at_command=windows[0][1],
           projected=a["entity"]in f["boxes"]and windows[0][1],
           intersects_origin=[i for i,v,h,r in windows if h],intersects_later_body=[i for i,v,h,r in windows if r]))
    return dict(t=t,room=room,source=opening,frames=exposure,forecast=f,system=bool(origin["moving"]&1),
        warning=signal,other=other,warning_before=t-first if first is not None else None,
        visible=bool(tracks),available=on(access[t],"ready"),action=access[t]["action"],
        ack=ack,gap=missed,evade=evade,onset=onset,finished=stopped,ready=next_ready,swap=swap,
        next_press=next_press,active=old_active,pulses=phase,damage=hits)


def attack_inputs(rows,access,runs,segments_at,tracks_at,positive):
    items=[];last=None
    index={}
    for t,row in enumerate(rows):
        if jump(rows,t):last=t
        index[t]=last
    for tick,group in positive.items():
        for d in group:
            owner=d["owner"];room=d["room"]
            source=bool(owner and not d["shot"] and any(i<len(rows)and rows[i]["room"]==room and rows[i]["source"]==owner and rows[i]["box"]
                                for i in range(max(0,tick-22),tick)))
            seq=sorted({u for j in range(max(0,tick-2),tick+1)for u in segments_at.get(j,[])if owner and runs[u]["room"]==room and runs[u]["source"]==owner})
            matched=[i for i in seq if any(tick-2<=j<=tick for j in runs[i]["touches"])]
            prev=index.get(tick-1)
            if prev is not None and (rows[prev]["room"]!=room or tick-prev>180):prev=None
            links=[]
            if prev is not None:
                for run in sorted({i for j in range(prev,tick)for i in segments_at.get(j,[])}):
                    phase=runs[run]
                    if phase["source"]!=owner or not owner:continue
                    frozen=[j for j in range(max(phase["start"],prev),min(phase["end"]+1,tick))if touches(phase["samples"][j-phase["start"]],rows[prev])]
                    live=[j for j in phase["touches"]if prev<=j<tick]
                    links.append(dict(id=run,start=phase["start"]-prev,stop=min(tick,phase["end"])-prev,
                                   ended_before_hit=phase["end"]<tick-2,overlap_standing=[j-prev for j in frozen],
                                   overlap_actual=[j-prev for j in live]))
            items.append(dict(d,readable=source,activated=seq,coincident=matched,previous=prev,
                         previous_age=tick-prev if prev is not None else None,
                         last_warning=bool(prev is not None and rows[prev]["moving"]&2),
                         earlier=links))
    return items


def gather(play):
    state=inputs(play);end=json.loads((play/"episode.json").read_bytes())["end"]
    rows=list(stream(play/"threat-inputs.bin",{}));acts=list(read_access(play/"availability.bin"))
    require(len(state)==len(rows)==len(acts)and all(x["t"]==i and state[i]["mask"]==x["key"] for i,x in enumerate(rows)),"control clock")
    log=defaultdict(list);positive=defaultdict(list)
    for h in receipts(play/"hurt-receipts.tsv"):log[h["t"]+1].append(h)
    for m in effects(state,end):
        if m["change"]<=0:continue
        cue,why=receiver(m,rows,log)
        positive[m["t"]].append(dict(t=m["t"],room=m["room"],amount=m["change"],
           owner=cue["owner"]if cue else None,shot=cue["shot"]if cue else None,attribution=why))
    seen,pulses,live,tracks=segments(rows)
    onsets=[local(rows,acts,i,pulses,live,tracks,positive) for i in range(len(rows))if jump(rows,i)]
    problems=attack_inputs(rows,acts,pulses,live,tracks,positive)
    for p in pulses:p.pop("samples")
    return dict(observations=len(rows),visible=sum(bool(r["box"])for r in rows),
      warnings=sum(bool(r["moving"]&2)for r in rows),ranges=seen,activations=pulses,requests=onsets,damage=problems)


def report(cases):
    spans=[s for row in cases for s in row["ranges"]]
    hits=[x for c in cases for x in c["damage"]]
    all_pulses=[p for c in cases for p in c["activations"]]
    requests=[x for case in cases for x in case["requests"]]
    details={}
    for label,group in (
        ("all",requests),("visible",[x for x in requests if x["visible"]]),
        ("warning",[x for x in requests if x["warning"]]),
        ("only",[x for x in requests if x["warning"]and not x["other"]]),
        ("other",[x for x in requests if x["other"]and not x["warning"]])):
        m=dict(n=len(group),full=sum(r["frames"]==60 for r in group),ack=sum(r["ack"]for r in group),
           credit=sum(r["ack"]and r["onset"]is not None for r in group),
           alert=sum(r["forecast"]["shared"]is not None for r in group),sweeps=sum(bool(r["forecast"]["moving"])for r in group),
           prior_active=sum(bool(r["active"])for r in group),
           dash_busy=distribution([r["finished"]-r["onset"]for r in group if r["finished"]is not None]),
           ready=distribution([r["ready"]for r in group if r["ready"]is not None]),
           swap=distribution([r["swap"]for r in group if r["swap"]is not None]),
           any_hurt=sum(bool(r["damage"])for r in group),damage_source=sum(any(e["potential_source"]for e in r["damage"])for r in group))
        for a,b in ((1,6),(7,22),(23,60)):
            m[str(b)]=dict(full=sum(r["frames"]>=b for r in group),
              active=sum(any(u["start"]<=b and u["end_observed"]>=a for u in r["pulses"])for r in group),
              origin=sum(any(a<=v<=b for u in r["pulses"]for v in u["intersects_origin"])for r in group),
              actual=sum(any(a<=v<=b for u in r["pulses"]for v in u["intersects_later_body"])for r in group),
              hurt=sum(any(a<=v["lead"]<=b for v in r["damage"])for r in group))
        details[label]=m
    owners=[r for r in hits if r["readable"]]
    return dict(cases=len(cases),visible_cases=sum(d["visible"]>0 for d in cases),ticks=sum(d["observations"]for d in cases),
         warnings=sum(q["warnings"]for q in cases),visible=sum(q["visible"]for q in cases),intervals=len(spans),
         reappeared=sum(q["reappearance"]for q in spans),unused=sum(q["count"]==0 for q in spans),
         signals=len(all_pulses),first_active=sum(p["at_open"]for p in all_pulses),
         overlapping=sum(bool(d["touches"])for d in all_pulses),unprotected=sum(bool(d["unguarded"])for d in all_pulses),
         all_hurt=len(hits),same_owner_without_shot=len(owners),owner_activation=sum(bool(x["activated"])for x in owners),
         coincident=sum(bool(d["coincident"])for d in owners),prior_alert=sum(r["last_warning"]for r in owners),
         prior_separate=sum(any(p["ended_before_hit"]for p in x["earlier"])for x in owners),
         prior_position_crossed=sum(any(p["ended_before_hit"]and p["overlap_standing"]for p in x["earlier"])for x in owners),
         requests=details)
