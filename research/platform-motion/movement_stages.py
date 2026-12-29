"""Character event attribution and timing without a room or opponent lookup table."""
from collections import Counter,defaultdict
from jump_witness import (flag, binary, link, rise, separation, difference, classify, totals, measures,
                          require, LAUNCH, SIGNALS)
from threat_stream import stream
from air_handover import read_table, digest
from cooldown_receipts import read_access, on
from joint_evidence import distribution


def records(play):
    result=[]
    clock={}
    actual={}
    for a,w,g,v,o in zip(binary(play/"jump-events.bin",clock),stream(play/"threat-inputs.bin",actual),
                          read_table(play/"joint-coverage.tsv"),read_access(play/"availability.bin"),
                          read_table(play/"outcomes.tsv"),strict=True):
        link(a,w,g)
        require(v["t"]==a["t"]==int(o["tick"]) and v["t"]==w["t"],"stages")
        require(int(o["mask"])==a["key"] and int(o["held"])==a["held"],"button chain")
        a.update(stage=v["action"],phase=v["phase"],evade=on(v,"evading"),immune=on(v,"invulnerable"),
                 fight=bool(int(o["fought"])),why=o["reason"],dmg=float(o["dealt"]),clock=w["actor_dt"],
                 dx=w["vx"],hp=w["hp"],facing=w["facing"],dash_ready=on(v,"ready"),body_live=bool(w["flags"]&1),opponents=w["foes"],threats=w["risks"])
        result.append(a)
    require(clock["n"]==actual["n"]==len(result),"totals")
    return result


def contact_segment(frames, index, limit=24):
    """Find the last read-back input, without using an earlier one past a newer edge."""
    point=frames[index]; cut="horizon";steps=[]
    for lag in range(1,min(index,limit)+1):
        before=frames[index-lag]
        cut=separation(point,before)
        if cut:
            break
        if before["key"]!=frames[index-lag+1]["held"]:
            cut="readback"
            break
        steps.append(before)
        if rise(before):
            return dict(edge=before["t"],age=lag,reason="latest",release=any(not v["key"]&16 for v in steps),
                        blocking=sum(flag(v,"block") for v in steps),locking=sum(v["locked"]for v in steps),
                        differing=sum(bool(v["key"]&~27)for v in steps),form=before["form"],
                        previous_stage=before["stage"],ended_stage=point["stage"])
    return dict(edge=None,age=None,reason=cut or ("beginning" if index<limit else "horizon"))


def contacts(frames,edges):
    events=[]
    paid={}
    direct={x["t"]+x["lag"]:x for x in edges if x["accepted"]}
    for i in range(1,len(frames)):
        current=frames[i]
        changes=difference(current,frames[i-1])
        if not changes:
            continue
        prev=contact_segment(frames,i)
        match=direct.get(i)
        key=prev["edge"]
        if sum(changes.values())!=1:
            status="multiple"
        elif key is None:
            status="unmatched"
        elif key in paid:
            status="consumed"
        elif match:
            require(match["t"]==key and match["event"]in changes,"unique direct link")
            status="primary"
        else:
            status="extended" if prev["age"]>6 else "ambiguous"
        if status in ("primary","extended"):
            paid[key]=i
        events.append(dict(t=i,engine=changes,source=prev,status=status))
    require(sum(x["status"]=="primary" for x in events)==len(direct),"partial accounting")
    return events


def annotate(frames,case,future=24):
    a=frames[case["t"]]
    t=a["t"];result=dict(t=t,blocked=flag(a,"block"),ground=flag(a,"ground"),ability=a["capacity"],
        used=a["used"],enabled=a["active"],stage=a["stage"],phase=a["phase"],fight=a["fight"],
        immune=a["immune"],evade=a["evade"],label=a["why"],canMove=flag(a,"valid"),mask=a["key"],jump=case["event"],
        kind=case["expecting"],present=case["accepted"],sent=case["next_held"],ready=case["known"],
        armed=a["active"]>0,play_time=a["clock"],room=a["room"],form=a["form"],
        above=a["roof"],touch=a["wall"],thin=bool(a["deck"]&1),floor=a["floor"])
    nxt=[];cause="window"
    for j in range(t+1,min(t+future+1,len(frames))):
        p=frames[j]
        if separation(a,p):
            cause=separation(a,p)
            break
        if p["held"]!=frames[j-1]["key"]:
            cause="readback"
            break
        nxt.append(p)
        if rise(p):
            cause="another"
            break
    if cause=="window" and len(nxt)<future:
        cause="end"
    result.update(visible=len(nxt),end=cause,
           first_motion=next((q["t"]-t for q in nxt if not flag(q,"ground")
                            and (a["y"]>q["y"] if case["expecting"]=="drop" else a["y"]<q["y"] and q["vy"]>0)),None),
           freed=next((q["t"]-t for q in nxt if not flag(q,"block")),None),
           contact_before_release=sum(q["roof"] for q in nxt[:6]),
           switch=any(q["key"]&512 for q in nxt[:6]),damage=max([0.]+[q["taken"]-a["taken"] for q in nxt[:6]]))
    if case["followup"]:
        trace=case["followup"]
        body=frames[t:t+trace["duration"]]
        result.update(touchdown=trace["first"],other_button=any(q["key"]&~27 for q in body),
          extra_edge=trace["later_press"] is not None,extra_native=trace["later_event"]>0,
          direction_change=any(q["key"]&3!=a["key"]&3 for q in body),roof=bool(trace["roof"]),wall=bool(trace["wall"]),
          stayed=trace["stable"],moved_support=trace["same"] is False,
          same_motion=all(q["key"]&~3==0 and q["key"]&3==a["key"]&3 for q in body[1:]) and
              not a["key"]&~27 and trace["later_event"]==0)
    return result


def summary(rows,events):
    groups={}
    for name,fn in (
        ("block",lambda r:r["blocked"]),
        ("evasion",lambda r:(r["blocked"],r["evade"])),
        ("phase",lambda r:(r["blocked"],min(4,max(0,int(r["phase"]*4))))),
        ("request",lambda r:(r["blocked"],r["kind"])),
        ("stage",lambda r:(r["blocked"],r["stage"])),
        ("movement",lambda r:(r["blocked"],r["ground"],r["used"]<r["ability"])),
        ("purpose",lambda r:(r["blocked"],r["fight"])),
        ("legal",lambda r:(r["blocked"],r["enabled"]>0,r["canMove"])),
        ("direction",lambda r:(r["blocked"],r["thin"],r["kind"])),
        ("progress",lambda r:(r["blocked"],r["form"])),
    ):
        t=defaultdict(Counter)
        for r in rows:
            t[str(fn(r))].update(dict(n=1,event=int(r["present"]),motion=int(r["first_motion"]is not None),
              delay=int(r["extended"]),readback=int(r["sent"]),airborne_contact=int(r["contact_before_release"]>0)))
        groups[name]={k:dict(v)for k,v in t.items()}
    fly=[r for r in rows if r["present"]]
    same=[r for r in fly if r["same_motion"] and r["touchdown"]is not None]
    return dict(groups=groups,n=len(rows),total=len(fly),extra=sum(r["extended"]for r in rows),
        events=dict(Counter(e["status"]for e in events)),extended_delays=distribution([e["source"]["age"]for e in events if e["status"]=="extended"]),
        true_first=distribution([r["touchdown"]for r in fly if r["touchdown"]is not None]),
        same=distribution([r["touchdown"]for r in same]),late_same=sum(r["touchdown"]>22 for r in same),
        wrong_without_event=sum(not r["present"] and r["first_motion"]is not None for r in rows),
        native_no_first6=sum(r["present"] and (r["first_motion"]is None or r["first_motion"]>6)for r in rows),
        roof6=sum(r["present"] and r["contact_before_release"]>0 for r in rows),actual_ceiling=sum(r["roof"]for r in fly))


def audit(play,prior):
    frames=records(play)
    cases=[classify(frames,i)for i,r in enumerate(frames)if rise(r)]
    require(cases==prior["data"] and measures(cases)==prior["summary"],"earlier protocol")
    engine=contacts(frames,cases)
    extras={c["source"]["edge"] for c in engine if c["status"]=="extended"}
    data=[annotate(frames,q)for q in cases]
    for x in data:
        x["extended"]=x["t"]in extras
    require(not any(r["extended"] and r["present"] for r in data),"two matches for one control")
    return dict(events=engine,data=data,analysis=summary(data,engine),
     hashes={k:digest(play/k)for k in ("jump-events.bin","jump-fields.txt","availability.bin","joint-coverage.tsv","threat-inputs.bin","outcomes.tsv")})
