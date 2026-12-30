"""Build the complete risk set and independent state packets from unfiltered game observations."""
from collections import Counter
import io
import math
import struct

from air_handover import read_table
from jump_witness import flag
from movement_stages import records
from airborne_snapshot import OBS,DANGER,surface,checks
from flight_projection import encode
from observed_flight import MODES,compare,scope,journal
from tracking_identity import decode_current,trace,confirmed
from threat_stream import require,stream,bits
from suffix_review import timeline


def fields(frame,r):
    require(frame["key"]==int(r["mask"]) and frame["held"]==int(r["held"]) and
        frame["room"]==int(r["room"]) and frame["t"]==int(r["tick"]),"controller observation")
    source,target,goal=(int(r[z])for z in ("source","target","to"))
    available=bool(frame["body_live"] and not frame["evade"] and not flag(frame,"ground") and
        not flag(frame,"transformed")and flag(frame,"seen")and flag(frame,"valid")and
        not any(flag(frame,k)for k in ("block","bound","ignore")) and frame["key"]in (0,1,2)
        and int(r["requested"])and int(r["stateRoom"])==frame["room"]and min(source,target,goal)>=0 and r["head"])
    return dict(t=frame["t"],held=frame["held"],current=frame["key"],version=int(r["version"]),room=frame["room"],
          stage=int(r["planStage"]),actor=int(r["battleActor"]),head=r["head"],fought=bool(int(r["fought"])),
          source=source,target=target,goal=goal,eligible=available)


def observations(play):
    frames=records(play)
    require(0<len(frames)<=24000,"session")
    steering={};states=[None]*len(frames)
    for r in read_table(play/"steering.tsv"):
        t=int(r["tick"])
        require(0<=t<len(frames)and t not in steering,"one observation")
        steering[t]=r;states[t]=fields(frames[t],r)
    return frames,states,steering


def prefix(ordered):
    spans=[]
    for j,(signal,age,same)in enumerate(scope(ordered)):
        if signal=="open":spans.append(dict(begin=j,n=0,stage=ordered[j]["stage"]))
        if age:
            require(age==1+spans[-1]["n"] and j==spans[-1]["begin"]+age-1,"continuous window")
            spans[-1]["n"]=age
    return spans


def packet(play,frames,states,steering):
    table=list(scope(states))
    choose={i for i,v in enumerate(table)if v[1]}
    hazards={q["t"]:q for q in stream(play/"threat-inputs.bin",{}) if q["t"]in choose}
    layout,maps=surface(play)
    forms={"":0};data=io.BytesIO()
    data.write(struct.pack("<8sii",b"SGAPRTR1",len(frames),len(maps))+layout)
    markers=[];windows=prefix(states)
    for t,f in enumerate(frames):
        forms.setdefault(f["form"],len(forms))
        scene=maps.get((f["room"],f["version"]))
        data.write(encode(f,scene,forms))
        data.write(struct.pack("<B",t in choose))
        if t not in choose:continue
        now=states[t];label=steering[t];risk=hazards[t];same=table[t][2]
        require(now["version"]==f["version"] and scene and scene["t"]<=t and
            max(now["source"],now["target"],now["goal"])<len(scene["floors"]),"verified scene")
        require(confirmed(steering.get(t-1)if table[t][1]>1 else None,label)==same,"actor and readback")
        require(risk["held"]==f["held"] and risk["key"]==f["key"],"actual action observed")
        jump=bool(flag(f,"capacity") and f["capacity"]>f["used"]>=0 and not f["roof"]and not f["held"]&16)
        dash=bool(f["dash_ready"]and not f["held"]&32)
        known=bits(risk,"collected")
        aim=float(label["land"]);gx=float(label["goalX"])
        require(math.isfinite(aim) and math.isfinite(gx),"unobserved target")
        data.write(OBS.pack(now["source"],now["target"],now["goal"],aim,gx,now["version"],f["key"],
                    jump,dash,known,len(risk["risk"])))
        for v in risk["risk"]:data.write(DANGER.pack(*v))
        data.write(struct.pack("<B",same))
        markers.append(dict(**now,x=f["x"],y=f["y"],jump=jump,dash=dash,known=known,tracked=same,
                            hazards=len(risk["risk"])))
    require(sum(v["n"]for v in windows)==len(markers)==len(choose),"coverage")
    data.write(struct.pack("<i",len(markers)))
    for q in markers:data.write(struct.pack("<iii",q["t"],1,q["current"]))
    for bounds in windows:
        after=bounds["begin"]+bounds["n"]
        bounds["stop"]=("session_end"if after>=len(table)else table[after][0])
    return data.getvalue(),dict(n=len(frames),windows=windows,current=markers,
        truth=[dict(t=u["t"],buttons=[u["current"]]) for u in markers])


def check_play(path,play,markers,actual=None):
    collection,proof=checks(path,play,markers,visitor=decode_current)
    pairs={};positions={}
    for v,q in zip(collection,markers["current"],strict=True):
        t=v["t"]
        require(t==q["t"] and t not in positions and q["tracked"]==v["extra"]["tracked"],"clock and tracked actor")
        if actual is not None:pairs[t]=compare(actual[t],v,q,q["actor"])
        positions[t]=dict(state=q,**v["extra"])
    if actual is not None:require(set(pairs)==set(actual),"independent response coverage")
    events=[]
    for span in markers["windows"]:
        begin=span["begin"]
        tests={}
        for name in MODES:
            if name in ("protected","free"):out=timeline(positions,span,name)
            else:out=trace(positions,span,name)
            tests[name]=out
        events.append(dict(t=begin,bounds=span,methods=tests))
    return proof,pairs,events


def consequence(frames,t,horizon=120):
    """What the actual player did, never the outcome of a counterfactual instruction."""
    start=frames[t]
    reason="timeout";end=t;landing=-1;flips=0;roof=0;prior=0;hit=0
    for i in range(t+1,t+horizon+1):
        if i>=len(frames):reason="end";break
        f=frames[i];p=frames[i-1]
        if any(start[k]!=f[k]for k in ("room","version","player","form","epoch")):
            reason="identity";break
        if p["key"]!=f["held"]or f["sampled"]!=262143:
            reason="readback";break
        if not flag(f,"seen")or not f["body_live"]:
            reason="inactive";break
        end=i
        side=p["key"]&3
        if side in (1,2):
            flips+=int(bool(prior and prior!=side));prior=side
        hit+=max(0,f["taken"]-p["taken"])
        roof+=int(f["roof"]and not p["roof"])
        if flag(f,"ground"):
            landing=f["floor"]
            reason="contact" if landing>=0 else "unknown_floor";break
    return dict(stop=reason,age=end-t,floor=landing,damage=hit,reversals=flips,ceiling=roof,
                observed_delta=frames[end]["dmg"]-start["dmg"])


def statistics(ticks,hz):
    if not ticks:return dict(n=0)
    ordered=sorted(ticks)
    result=dict(n=len(ticks),mean=sum(ticks)*1e6/(len(ticks)*hz))
    for n in (50,95,99,100):
        result["p"+str(n)]=ordered[math.ceil(n*len(ticks)*.01)-1]*1e6/hz
    return result


def measure(play):
    frames,states,steering=observations(play)
    header,current,cost=journal(play/"flight-study.bin",frames,states)
    data,requests=packet(play,frames,states,steering)
    require(header["n"]==len(frames) and len(header["windows"])==len(requests["windows"])and
        all(x=={k:y[k]for k in x}for x,y in zip(header["windows"],requests["windows"],strict=True)),"independent window counts")
    facts={}
    for q in requests["current"]:
        t=q["t"];facts[t]=consequence(frames,t)
    header.update(us_all=statistics(cost,header["hz"]),us_active=statistics([cost[t] for t in current],header["hz"]),
                  trigger_stages=dict(Counter(x["stage"]for x in requests["windows"])))
    return data,requests,header,current,facts
