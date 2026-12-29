"""Compare frozen risk footprints to future bodies and to open-loop movement.
This is strictly retrospective. Future commands and poses never reach the player.
"""
from __future__ import annotations
from collections import Counter
import math
import struct

from air_handover import FULL,digest,read_table
from joint_binary import read_tape,need
from joint_evidence import distribution

SPAN=22
TAPS=(1,6,12,22)
POSE=struct.Struct("<i4fi")
STEP=struct.Struct("<BffiBBBffiBBBB")


def poses(folder,n):
    values={}
    for item in read_table(folder/"steering.tsv"):
        tick=int(item["tick"])
        need(0<=tick<n and tick not in values,"pose bounds")
        if (int(item["sampled"])!=FULL or item["actorReady"]!="1" or
              float(item["width"])<=0 or float(item["height"])<=0):continue
        values[tick]=dict(x=float(item["x"]),y=float(item["y"]),width=float(item["width"]),height=float(item["height"]),
            deck=int(item["from"])if item["ground"]=="1"else -1,ground=item["ground"]=="1",head=item["head"],
            roof=item["ceiling"]=="1",wall=item["left"]=="1"or item["right"]=="1",room=int(item["room"]),
            version=int(item["version"]),usable=item["inputLock"]=="0",dashing=item["evade"]=="1")
    return values


def write_observed(folder,output):
    n=(folder/"actions.bin").stat().st_size//4
    samples=poses(folder,n)
    with output.open("xb")as f:
        f.write(struct.pack("<8si",b"SGPOSE01",n))
        for t,b in sorted(samples.items()):
            f.write(POSE.pack(t,b["x"],b["y"],b["width"],b["height"],b["deck"]))
        f.write(struct.pack("<i",-1))
    return len(samples)


def inputs(folder):
    tape=[k[0]for k in struct.iter_unpack("<I",(folder/"actions.bin").read_bytes())]
    states=[]
    for j,r in enumerate(read_table(folder/"outcomes.tsv")):
        need(int(r["tick"])==j and int(r["mask"])==tape[j],"key identity")
        states.append(dict(t=j,mask=tape[j],held=int(r["held"]),sampled=int(r["sampled"]),room=int(r["room"]),
           version=int(r["version"]),valid=int(r["valid"])==1,shield=float(r["shield"]),taken=float(r["taken"]),hp=float(r["hp"])))
    need(len(tape)==len(states),"complete cases")
    return states


def parse(file,n):
    need(STEP.size==32,"step size")
    with file.open("rb")as f:
        need(struct.unpack("<8sii",f.read(16))==(b"SGFUTR01",n,SPAN),"header")
        total=0;last=-1
        while True:
            tick,length,risks=struct.unpack("<3i",f.read(12))
            if tick==-1:
                need(length==total and risks==last and not f.read(1),"footer")
                return
            need(last<tick<n and length==min(SPAN,n-1-tick)and 0<=risks<=80,"shape")
            last=tick;total+=1
            frame=[]
            for _ in range(length):
                q=STEP.unpack(f.read(STEP.size))
                need(q[0]&~59==0 and q[5]in (0,2,3) and q[11]in (0,2,3) and q[13]in (0,2,3,255),"mask")
                a,b={"x":q[1],"y":q[2],"deck":q[3],"contact":q[4],"danger":q[5],"fixed":q[6]},{
                  "x":q[7],"y":q[8],"deck":q[9],"contact":q[10],"danger":q[11],"fixed":q[12]}
                need(all(math.isfinite(z[k])for z in [a,b]for k in ["x","y"]),"coordinates")
                frame.append(dict(movement=q[0],calibrated=a,default=b,actual_overlap=q[13]))
            yield tick,risks,frame


def evidence(sample,episode,trajectory,stages):
    t=sample["t"];start=episode[t];geometry=sample["geometry"]
    first=trajectory.get(t)
    ready=(first and first["usable"]and first["head"]==sample["form"]and first["room"]==start["room"]
           and first["version"]==start["version"])
    if ready:need(all(math.isclose(first[k],sample["body"][k],abs_tol=2e-5,rel_tol=2e-6)for k in ("x","y","width","height")),"body")
    need(start["room"]==geometry["room"] and start["version"]==geometry["version"],"location")
    age=visible=0;issue=None;limit=None;impact=None;mixed=False
    actual=[];spatial=[];full=[];prior=[];fixed=[];evading=[];points=[]
    if not ready:issue="start"
    for j,z in enumerate(stages,1):
        s=episode[t+j];earlier=episode[t+j-1]
        want=earlier["mask"]&59&~((episode[t+j-2]["mask"]if t+j>=2 else sample["prior"])&(16|32))
        need(z["movement"]==want,"edge alignment")
        if s["room"]!=start["room"]:limit="room";break
        if s["sampled"]!=FULL or s["held"]!=earlier["mask"]:limit="readback";break
        age=j
        if impact is None and s["taken"]>start["taken"]:impact=j
        if issue is not None:continue
        b=trajectory.get(t+j)
        if s["version"]!=start["version"]:issue="geometry";continue
        if not s["valid"]:issue="inactive";continue
        if not b:issue="unknown";continue
        if not b["usable"]or b["room"]!=s["room"]or b["version"]!=s["version"]:issue="inactive";continue
        if b["head"]!=first["head"]:issue="changed";continue
        if b["ground"]and b["deck"]<0:issue="missing_floor";continue
        need(z["actual_overlap"]!=255,"recorded pose missing")
        visible=j
        mixed|=bool(earlier["mask"]&~59)
        if b["dashing"]:evading.append(j)
        if z["actual_overlap"]&1:actual.append(j)
        if z["actual_overlap"]&2:spatial.append(j)
        if z["calibrated"]["danger"]&1:full.append(j)
        if z["default"]["danger"]&1:prior.append(j)
        if z["calibrated"]["fixed"]:fixed.append(j)
        if j not in TAPS:continue
        point=dict(age=j,other=mixed,ceiling=b["roof"],wall=b["wall"],ground=b["ground"],dash=b["dashing"])
        for name in ("calibrated","default"):
            entry=z[name]
            dx,dy=abs(entry["x"]-b["x"]),abs(entry["y"]-b["y"])
            point[name]=dict(x=dx,y=dy,distance=math.hypot(dx,dy),ground=entry["deck"]>=0,
                  deck=entry["deck"]==b["deck"],ceiling=bool(entry["contact"]&2),wall=bool(entry["contact"]&1))
        points.append(point)
    if age<SPAN and limit is None:limit="terminal"
    label=impact if impact and impact<=visible else None
    return dict(t=t,room=start["room"],version=start["version"],form=sample["form"],floor=sample["body"]["floor"],
         age=age,visible=visible,stop=limit or "full",coverage=issue or limit or "full",
         threats=len(sample["risks"]),shield=start["shield"],mixed=mixed,inbound=impact,label=label,
         actual=actual,spatial=spatial,calibrated=full,default=prior,fixed=fixed,dash=evading,points=points)

def horizons(rows):
    outcome={}
    for lag in TAPS:
        points=[z for r in rows for z in r["points"]if z["age"]==lag]
        stats={}
        for name,group in (("all",points),("movement",[x for x in points if not x["other"]]),("mixed",[x for x in points if x["other"]])):
            bag=dict(n=len(group),ground=sum(t["ground"]for t in group),dash=sum(t["dash"]for t in group),
                wall=sum(t["wall"]for t in group),ceiling=sum(t["ceiling"]for t in group))
            for arm in ("calibrated","default"):
                b={k:distribution([t[arm][k]for t in group])for k in ("x","y","distance")}
                b.update(ground_match=sum(t["ground"]==t[arm]["ground"]for t in group),
                     platform_match=sum(t["ground"]and t[arm]["deck"]for t in group))
                for attr in ("wall","ceiling"):
                    b[attr]=dict(present=sum(t[arm][attr]for t in group),hits=sum(t[attr]and t[arm][attr]for t in group))
                bag[arm]=b
            stats[name]=bag
        outcome[str(lag)]=stats
    return outcome


def risk(rows):
    damage=[x for x in rows if x["inbound"]is not None]
    paths={}
    for condition in ("threats","actual","calibrated","default","spatial"):
        hit=sum(bool(x[condition])for x in damage);overlaps=sum(bool(x[condition])for x in rows)
        out=dict(indicated=overlaps,hit=hit,uncovered=len(damage)-hit,without_injury=overlaps-hit)
        if condition!="threats":
            errors=[min(abs(x["inbound"]-j)for j in x[condition])for x in damage if x[condition]]
            out.update(nearest=distribution(errors),within_two=sum(e<=2 for e in errors))
        paths[condition]=out
    return dict(n=len(rows),injury=len(damage),dash=sum(bool(x["dash"])for x in rows),shield=sum(x["shield"]>0 for x in rows),
          moving_into_fixed=sum(bool(x["fixed"])for x in rows),indicators=paths)


def disjoint(rows):
    next_time=-1
    for r in rows:
        if r["t"]<next_time:continue
        yield r
        next_time=r["t"]+SPAN


def summarize(rows):
    mature=[r for r in rows if r["age"]==SPAN]
    fully=[r for r in mature if r["visible"]==SPAN]
    answer=dict(n=len(rows),observable=len(mature),complete=len(fully),partial=len(mature)-len(fully),
        coverage=dict(Counter(r["coverage"]for r in rows)),horizons=horizons(rows),risk=risk(fully),motion=risk([x for x in fully if not x["mixed"]]),
        mixed=risk([x for x in fully if x["mixed"]]),dash=risk([x for x in fully if x["dash"]]))
    answer["sensitivity"]={key:dict(n=len(group),injured=sum(r["inbound"]is not None for r in group),
           visible_at_start=sum(r["inbound"]is not None and bool(r["threats"])for r in group))
           for key,group in (("all",mature),("missing",[r for r in mature if r["visible"]<SPAN]))}
    return answer


def measure(play,replay):
    states=inputs(play);pos=poses(play,len(states));samples=[]
    for x,(t,count,trace)in zip(read_tape(play/"joint-inputs.bin"),parse(replay,len(states)),strict=True):
        need(x["result"]["valid"]and t==x["t"]and count==len(x["risks"]),"matching source")
        samples.append(evidence(x,states,pos,trace))
    links={f.name:digest(f)for f in [play/"actions.bin",play/"steering.tsv",play/"outcomes.tsv",play/"joint-inputs.bin",replay]}
    return dict(bindings=links,primary=summarize(list(disjoint(samples))),overlap=summarize(samples),events=samples)
