"""Compare projected and observed displacements by in-room instance and time, not item names."""
from collections import Counter,defaultdict
from statistics import fmean
import math
from joint_evidence import distribution
from threat_stream import bits,require


def projectiles(q):
    return {u[0]:dict(x=q["x"]+u[1],y=q["y"]+u[2],vx=u[3],vy=u[4],amount=u[6],w=u[7],h=u[8])for u in q["shot"]}


def segments(rows):
    before=None;names={};last_seen={};carry={};run=0
    for q in rows:
        current=projectiles(q)
        if before is None or before["room"]!=q["room"]or before["t"]+1!=q["t"]:
            last_seen={};names={};carry={};old={}
        updated={}
        for key,b in current.items():
            if key not in old:
                run+=1;names[key]=run
                yield dict(phase="first",t=q["t"],id=key,seen=key in last_seen,segment=run)
            else:
                a=old[key];dx=b["x"]-a["x"];dy=b["y"]-a["y"]
                norm=math.hypot(a["vx"],a["vy"]);distance=math.hypot(dx,dy)
                candidates={"raw":1.,"hz60":1/60,"game":before["dt"],"unity":before["unity_dt"]}
                error={k:math.hypot(a["vx"]*step-dx,a["vy"]*step-dy)for k,step in candidates.items()}
                error["zero"]=distance
                if key in carry:error["repeat"]=math.hypot(dx-carry[key][0],dy-carry[key][1])
                alpha=(a["vx"]*dx+a["vy"]*dy)/(norm*norm)if norm>1.e-7 else None
                settled=norm<1e-5
                update=math.hypot(a["vx"]-b["vx"],a["vy"]-b["vy"])>1e-5
                yield dict(phase="step",t=q["t"],id=key,segment=names[key],speed=norm,moved=distance,
                     alpha=alpha,game=before["dt"],unity=before["unity_dt"],delta=error,still=settled,changed=update,
                     identical=distance<1e-5,paused=not (bits(before,"valid")and bits(q,"valid")) or before["dt"]<=0,
                     discontinuity=distance>max(1.,4*max(a["w"],a["h"])))
                updated[key]=(dx,dy)
            last_seen[key]=q["t"]
        if before is not None:
            for key in old.keys()-current.keys():
                yield dict(phase="end",t=q["t"],id=key,segment=names[key])
        old=current;carry=updated;before=q


def errors(rows):
    on=defaultdict(list)
    for r in rows:on[r["segment"]].append(r)
    data=dict(pairs=len(rows),tracks=len(on),directional=distribution([x["alpha"]for x in rows if x["alpha"]is not None]),
              movement=distribution([x["moved"]for x in rows]))
    for k in ("raw","hz60","game","unity","repeat","zero"):
        available=[r for r in rows if k in r["delta"]]
        means=[fmean(r["delta"][k]for r in seq if k in r["delta"]) for seq in on.values()if any(k in r["delta"]for r in seq)]
        data[k]=dict(per_sample=distribution([r["delta"][k]for r in available]),per_track=distribution(means))
    return data


def velocity_metrics(source):
    rows=[z for z in source if z["phase"]=="step"]
    moving=[z for z in rows if not z["still"]and not z["paused"]]
    settled=[r for r in moving if not r["changed"]and not r["discontinuity"]]
    return dict(transitions=dict(Counter(v["phase"]for v in source)),returning=sum(x["phase"]=="first"and x["seen"]for x in source),
      breaks=sum(z["discontinuity"]for z in rows),zero_movement=sum(z["identical"]for z in rows),
      all=errors(rows),active=errors(moving),stable=errors(settled),no_speed=errors([v for v in rows if v["still"]]),
      changed=errors([x for x in moving if x["changed"]]),large=errors([x for x in rows if x["discontinuity"]]),
      repeatable=errors([z for z in moving if "repeat"in z["delta"]]))


def joint_projection(q):
    require(bits(q,"collected"),"unsupported projection")
    return q["risk"]


def at_point(box,step,pose,margin=True,ignore_time=False):
    x,y,vx,vy,w,h,_,ux,uy,rx,ry,a,b=box
    if not ignore_time and not a<=step<=b:return False
    half=pose["width"]+(.075 if margin else 0)
    height=pose["height"]*.5+(.04 if margin else 0)
    dx=x+vx*step-pose["x0"]
    dy=y+vy*step-pose["y0"]-.5*pose["height"]
    if abs(dx)>w+half or abs(dy)>h+height:return False
    if rx<=0 or ry<=0:return True
    return abs(dx*ux+dy*uy)<=rx+abs(ux)*half+abs(uy)*height and abs(dy*ux-dx*uy)<=ry+abs(uy)*half+abs(ux)*height


def box_projection(z):
    _,_,l,b,r,h,vx,vy,live=z
    return ((l+r)*.5,(b+h)*.5,vx,vy,(r-l)*.5,(h-b)*.5,0.,0.,0.,0.,0.,1,22)


def overlaps(q,future,steps):
    forecast=any(at_point(z,steps,future)for z in q["risk"])
    any_box=active=moving=False
    for x in q["box"]:
        p=box_projection(x)
        if at_point(p,steps,future):
            any_box=True
            active|=bool(x[-1])
            moving|=math.hypot(x[6],x[7])>1e-6
    return dict(shared=forecast,box=any_box,active=active,motion=moving,union=forecast or any_box)
