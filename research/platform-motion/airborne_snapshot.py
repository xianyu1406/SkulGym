"""Verify a recoverable flight snapshot before attaching any later labels."""
from collections import Counter,defaultdict
import hashlib
import io
import math
import statistics
import struct

from air_handover import read_table
from flight_projection import geometry,encode,pack_scene,consume,motor_check,compare_geometry,FIELDS
from movement_stages import records
from joint_binary import MOTOR
from threat_stream import stream,bits,DANGER,require
from jump_witness import flag
from release_trajectory import LINE

OBS=struct.Struct("<3i2fii3Bi")
STEP=struct.Struct("<4i3f")
BRANCHES=("hold","release","aim","later")


def surface(play):
    order,layout=geometry(play)
    edges=defaultdict(list)
    for row in read_table(play/"graph.tsv"):
        if row["kind"]!="move":
            continue
        k=int(row["room"]),int(row["version"])
        require(k in layout and int(row["tick"])==layout[k]["t"],"geometry epoch")
        edges[k].append(LINE.pack(int(row["id"]),int(row["target"]),int(row["flags"]),
                  *(float(row[name])for name in ("left","right","seconds","penalty"))))
    packet=io.BytesIO()
    pack_scene(packet,order,layout)
    for k in order:
        packet.write(struct.pack("<i",len(edges[k])))
        packet.write(b"".join(edges[k]))
    return packet.getvalue(),layout


def movement_input(play,offers):
    frames=records(play)
    table={v["t"]:v for v in offers}
    require(len(table)==len(offers) and len(frames)==24000,"single notification per tick")
    clip={int(v["tick"]):v for v in read_table(play/"steering.tsv")}
    timing={}
    threats={r["t"]:r for r in stream(play/"threat-inputs.bin",timing)if r["t"] in table}
    bundle,layout=surface(play)
    forms={"":0}
    data=io.BytesIO()
    data.write(struct.pack("<8sii",b"SGAPRE01",len(frames),len(layout)))
    data.write(bundle)
    marker=[]
    for i,r in enumerate(frames):
        require(i==r["t"],"time")
        forms.setdefault(r["form"],len(forms))
        active=layout.get((r["room"],r["version"]))
        data.write(encode(r,active,forms))
        data.write(struct.pack("<B",i in table))
        if i not in table:
            continue
        q=table[i];a=clip[i];danger=threats[i]
        require(active and active["t"]<=i and
           (q["room"],q["version"])==(r["room"],r["version"])==
           (int(a["room"]),int(a["version"])),"current geometry")
        require(q["key"]==r["key"]==int(a["mask"])==danger["key"] and r["key"] in (0,1,2)
               and int(a["planStage"])==q["stage"]==4 and q["can"]["cause"]=="available","current command")
        require(r["held"]==int(a["held"]) and all(abs(float(a[k])-r[k])<1e-4 for k in
             ("x","y","width","height","vy")) and
             not flag(r,"ground") and not flag(r,"block") and not flag(r,"bound") and
             not r["evade"] and r["sampled"]==262143,"observed body")
        source,target,goal=[int(a[k])for k in ("source","target","to")]
        require((source,target,goal)==(q["source"],q["target"],q["goal"])and
            min(source,target,goal)>=0 and max(source,target,goal)<len(active["floors"]),"target ids")
        seen=bits(danger,"collected")
        aim=float(a["land"]);gx=float(a["goalX"])
        require(math.isfinite(aim) and math.isfinite(gx),"visible destination")
        air=bool(q["can"]["next_jump"])
        dash=bool(q["can"]["possible_dash"])
        data.write(OBS.pack(source,target,goal,aim,gx,q["version"],q["key"],air,dash,seen,len(danger["risk"])))
        for v in danger["risk"]:
            data.write(DANGER.pack(*v))
        marker.append(dict(t=i,scene=active["idx"],age=i-active["t"],current=q["key"],known=seen,
            hazards=len(danger["risk"]),jump=air,dash=dash,source=source,target=target,goal=goal,
            aim=aim,gx=gx,x=r["x"],y=r["y"],heading=r["facing"],held=r["held"],
            velocity=r["vy"],basis=hashlib.sha256(data.getvalue()).hexdigest()))
    require(len(marker)==len(offers),"all declared requests")
    prefix=data.tell()
    data.write(struct.pack("<i",len(marker)))
    labels=[]
    for item in marker:
        t=item["t"]
        q=table[t]
        count=q["remaining"]
        require(0<count<=120 and q["seen"],"first support required")
        later=frames[t+count]
        require(later["floor"]==q["arrival"] and flag(later,"ground"),"landing truth")
        require(all((v["room"],v["version"],v["form"])==(q["room"],q["version"],q["head"])
                    for v in frames[t:t+count+1]),"same episode")
        step_keys=[x["key"]&59 for x in frames[t:t+count]]
        require(all(frames[t+j+1]["held"]==frames[t+j]["key"] and frames[t+j+1]["sampled"]==262143
                    for j in range(count)),"prefix readback")
        data.write(struct.pack("<ii",t,count))
        data.write(struct.pack("<%di"%count,*step_keys))
        labels.append(dict(t=t,buttons=step_keys,landing=q["arrival"],length=count,result=q["result"],
             x=[f["x"]for f in frames[t+1:t+count+1]],y=[f["y"]for f in frames[t+1:t+count+1]],
             hurt=q["hurt"],hit=q["hit"],head=q["head"],moved=q["changed"],actor=q["actor_changed"]))
    return data.getvalue(),dict(n=len(frames),current=marker,truth=labels,prefix=prefix,frames=len(layout),
          packets=compare_geometry(play),total=timing)


def trajectory(file, known):
    n,=consume(file,"<i")
    require(1<=n<=120,"bounded forecast")
    values=[]
    for j in range(n):
        tick,key,events,floor,x,y,vy=consume(file,STEP)
        require(tick==j+1 and (key&~59)==0 and key&3!=3 and 0<=events<32 and
            (floor<0 or tick==n) and floor>=-1,"physical trace")
        require(bool(events&8)==bool(known and tick<=22) and not (events&16 and not events&8),"warning channel")
        values.append(dict(t=tick,key=key,flags=events,floor=floor,x=x,y=y,vy=vy))
    return values


def checks(path, folder, markers, visitor=None):
    outcomes=[];evidence={}
    with path.open("rb")as file:
        require(file.read(8)==b"SGAPRO01" and consume(file,"<i")== (markers["n"],),"forecast records")
        by_tick={u["t"]:u for u in markers["current"]}
        for i in range(markers["n"]):
            evidence[i]=dict(zip(FIELDS,consume(file,MOTOR),strict=True))
            active,=consume(file,"<B")
            require(active==int(i in by_tick),"matching decision")
            if not active:
                continue
            require(consume(file,"<i")== (i,),"time")
            predictions={name:trajectory(file,by_tick[i]["known"]) for name in BRANCHES[:3]}
            extent,=consume(file,"<i")
            require(0<=extent<=1048576 and (visitor is not None or not extent),"analysis extension")
            raw=file.read(extent)
            require(len(raw)==extent,"truncated extension")
            extension=visitor(raw,by_tick[i]) if visitor is not None else None
            outcomes.append(dict(t=i,parameters=evidence[i],predictions=predictions,extra=extension))
        require(consume(file,"<i")== (len(outcomes),),"targets")
        for p,truth in zip(outcomes,markers["truth"],strict=True):
            require(consume(file,"<i")== (p["t"],) and truth["t"]==p["t"],"fixed history")
            values=trajectory(file,by_tick[p["t"]]["known"])
            require(len(values)<=len(truth["buttons"]) and
               all(c["key"]==truth["buttons"][i]for i,c in enumerate(values)),"future control not aligned")
            p["predictions"]["later"]=values
        require(not file.read(1),"closure")
    comparison=motor_check(folder,evidence)
    require(not comparison["different"],"prior motor observations disagree")
    return outcomes,comparison


def assess(path, submitted, actual):
    horizon=min(len(path),actual["length"])
    same=0
    for step,held in zip(path,actual["buttons"]):
        if step["key"]!=held:break
        same+=1
    errors={};first=None
    for i in range(horizon):
        step=path[i]
        e=math.hypot(actual["x"][i]-step["x"],actual["y"][i]-step["y"])
        if i+1 in (1,3,6,12):
            errors[str(i+1)]=dict(distance=e,matched=i+1<=same)
        if e>.12 and first is None:first=i+1
    landing=path[-1]["floor"]
    arrived=landing>=0
    correct=landing==actual["landing"]
    return dict(n=len(path),same=same,matched_while_visible=same==horizon,
          first_error=first,residuals=errors,landed=arrived,landing=landing,
          correct=correct,within=correct and abs(len(path)-actual["length"])<=3,
          edge=landing==submitted["target"],goal=landing==submitted["goal"],
          origin=landing==submitted["source"],
          time_difference=len(path)-actual["length"] if arrived else None,
          ceiling=sum(bool(r["flags"]&1)for r in path),wall=sum(bool(r["flags"]&2)for r in path),
          static=sum(bool(r["flags"]&4)for r in path),exposure=sum(bool(r["flags"]&16)for r in path)if submitted["known"]else None,
          first=path[0]["key"])


def metric(group):
    report=dict(n=len(group),active=dict(Counter(g["result"]for g in group)),
               known=sum(g["known"] for g in group),hazards=sum(g["hazards"]>0 for g in group))
    for branch in BRANCHES:
        data=[g["evaluation"][branch] for g in group]
        score={k:sum(bool(v[k])for v in data)for k in ("landed","correct","within","edge","goal","origin","ceiling","wall","static","exposure")}
        score["errors"]={}
        for age in ("1","3","6","12"):
            rates=[v["residuals"][age]for v in data if age in v["residuals"]]
            eligible=[a["distance"]for a in rates if a["matched"]]
            score["errors"][age]=dict(n=len(rates),prefix=len(eligible),over=sum(x>.12 for x in eligible),
                 average=statistics.fmean(eligible)if eligible else None,median=statistics.median(eligible)if eligible else None)
        report[branch]=score
    return report
