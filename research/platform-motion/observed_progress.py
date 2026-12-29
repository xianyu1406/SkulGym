"""Screen unproductive-looking windows without using controller reason text to select them.

These are behaviour descriptions on observed states. The label does not
establish that an alternate goal or a different action would save time.
"""
import math

import numpy as np

MOVE = 1 | 2 | 8 | 16 | 32
COMBAT = 64 | 128 | 256 | 1024
INTERACTION = 2048
TASK = 0
PAUSED = 1
PROGRESS = 2
CONTINUOUS = 3
LABELS = ("transition", "locked", "advance", "unresolved")
SPANS = (120,240,480)
CATEGORIES = ("trying", "returning", "still", "moving")


def need(ok, why):
    if not ok:
        raise ValueError(why)


def change(a):
    return a[1:] != a[:-1]


def classify(a):
    transfer = change(a["room"]) | change(a["map"])
    busy = ((a["blocked"] > 0) | (a["dialogue"] > 0) |
            (a["scale"] <= 0) | (a["step_dt"] <= 0) | (a["globalDt"] <= 0))
    # A swap changes order, not necessarily the owned set.
    low, high = np.minimum(a["skull"], a["second"]), np.maximum(a["skull"], a["second"])
    advanced = (a["hp"][1:] > a["hp"][:-1]) | change(low) | change(high)
    for k in ("damage","kills","bosses","cleared","gold","bones","maxHp"):
        advanced |= change(a[k])
    labels = np.full(len(transfer),CONTINUOUS,dtype=np.int8)
    labels[advanced] = PROGRESS
    labels[busy[1:]|busy[:-1]] = PAUSED
    labels[transfer] = TASK
    return labels


def runs(present):
    cut = np.flatnonzero(np.diff(np.r_[False,present,False].astype(np.int8)))
    return [(int(start),int(stop)) for start,stop in zip(cut[::2],cut[1::2],strict=True)]


def windows(bounds, width):
    need(width>0,"width")
    start=[i for a,b in bounds for i in range(a,b-width+1,width)]
    return [(t,t+width) for t in start]


def reversals(values, minimum=.5):
    """A move to a new extremum must have a return of at least minimum."""
    start = values[0]
    low=high=start
    trend=count=0
    for v in values[1:]:
        if trend==0:
            low=min(low,v);high=max(high,v)
            if v-low>=minimum:
                trend=1
            elif high-v>=minimum:
                trend=-1
        elif trend==1:
            if high-v>=minimum:
                low=v;trend=-1;count+=1
            else:
                high=max(high,v)
        elif v-low>=minimum:
            high=v;trend=1;count+=1
        else:
            low=min(low,v)
    return count


def motion(xs,ys,controls):
    need(len(xs)==len(ys)==len(controls)+1 and len(controls)>0,"endpoints")
    path=np.hypot(np.diff(xs),np.diff(ys))
    total=float(path.sum())
    end=math.hypot(xs[-1]-xs[0],ys[-1]-ys[0])
    dx=float(np.ptp(xs));dy=float(np.ptp(ys))
    tx=reversals(xs);ty=reversals(ys)
    moved=int(np.count_nonzero(controls & MOVE))
    still=dx<=.25 and dy<=.25
    rev=tx+ty>=2
    kind="trying" if still and moved*4>=len(controls) else (
         "returning" if total>=8 and end<=total*.25 and rev else ("still" if still else "moving"))
    return dict(kind=kind,path=total,net=end,range_x=dx,range_y=dy,max_dt=float(path.max()),
                changes_x=tx,changes_y=ty,commanded=moved,large=bool(np.any(path>2)))


def profile(a, width, t, costs):
    j = t+width
    c = slice(t,j)
    before = slice(t,j+1)
    control=a["keys"][c]
    m=motion(a["footX"][before],a["footY"][before],control)
    focus=int(np.count_nonzero(a["interacting"][c]))
    use=int(np.count_nonzero(control & INTERACTION))
    dash=int(np.count_nonzero(a["pressed"][c].astype(np.int32) & 32))
    jump=int(np.count_nonzero(a["pressed"][c].astype(np.int32) & 16))
    risk=a["predictions1"][c]-a["predictions0"][c]
    active=a["enemyCount"][c]>0
    loss=np.diff(a["taken"][before])
    health=np.diff(a["hp"][before])
    physical=a["physics"][c]
    m.update(t=t,limit=j,n=width,room=int(a["room"][t]),map=int(a["map"][t]),form=int(a["skull"][t]),
             wall_us=float(costs[c].sum()),physical=int(physical.sum()),logic=float(a["step_dt"][c].sum()),
             focus=focus,use=use,clean=bool(not (m["large"] or focus or use)),
             resource_change=int(np.count_nonzero(np.diff(a["shield"][before]))),attack=int(np.count_nonzero(control&COMBAT)),
             ability=int(np.count_nonzero(control & (128|256|1024))),switch=int(np.count_nonzero(control&512)),
             dashboard=int(np.count_nonzero(control&(4096|8192))),fall=int(np.count_nonzero((control&24)==24)),
             dash=dash,jump=jump,left=int(np.count_nonzero(control&1)),right=int(np.count_nonzero(control&2)),
             unlocked=int(np.count_nonzero(a["cleared"][c])),guard=int(np.count_nonzero(a["invulnerable"][c])),
             before_actor=int(np.count_nonzero(a["hasDash"][c])),alert=int(np.count_nonzero(a["policyAction"][c])),
             visible=int(np.count_nonzero(active)),reported=int(np.count_nonzero(risk>0)),calls=int(risk.sum()),
             health=float(-health[health<0].sum()),damage=float(loss[loss>0].sum()),hits=int(np.count_nonzero(loss>0)),
             shield_fall=float(max(0,a["shield"][t]-a["shield"][j])),known_harm=int(np.count_nonzero((a["risk9"][c]>0)&(risk>0))),
             protection_events=int(np.maximum(0,np.diff(a["guardResponses"][before])).sum()))
    return m


def totals(rows):
    items=list(rows)
    extra={k:sum(x[k]for x in items)for k in (
        "n","physical","commanded","visible","attack","ability","use","focus","jump","fall","switch",
        "dash","reported","calls","alert","known_harm","unlocked","guard","protection_events","hits","changes_x","changes_y","dashboard")}
    extra.update({k:math.fsum(x[k]for x in items)for k in ("logic","wall_us","path","net","health","damage","shield_fall")})
    return dict(**extra,windows=len(items),unfiltered=sum(not r["clean"]for r in items),
       extreme=sum(r["large"]for r in items),any_hit=sum(r["hits"]>0 for r in items),
       fully_clear=sum(r["unlocked"]==r["n"] for r in items),fully_busy=sum(r["visible"]==r["n"] for r in items),
       no_enemies=sum(r["visible"]==0 for r in items),any_attack=sum(r["attack"]>0 for r in items),
       none_pressed=sum(r["commanded"]==r["use"]==r["attack"]==r["switch"]==0 for r in items))


def statistics(items):
    out={}
    for key in CATEGORIES:
        rows=[x for x in items if x["kind"]==key]
        out[key]=totals(rows)
        out[key+"_clean"]=totals(x for x in rows if x["clean"])
    screen=[x for x in items if x["kind"] in CATEGORIES[:2]]
    out["screen"]=totals(screen)
    out["clean"]=totals(x for x in screen if x["clean"])
    out["all"]=totals(items)
    return out


def observe(a, costs):
    n=len(costs)
    need(n>1 and all(len(v)==n for v in a.values()), "length")
    need(np.array_equal(a["tick"],np.arange(n)) and np.array_equal(a["requested"],a["held"]), "action")
    mask=a["held"].astype(np.int32)
    cov=classify(a)
    run=runs(cov==CONTINUOUS)
    data=dict(a,keys=mask)
    phases={}
    amounts=np.maximum(0,np.diff(a["taken"]))
    for code,label in enumerate(LABELS):
        flags=cov==code
        phases[label]=dict(n=int(flags.sum()),wall_us=float(costs[:-1][flags].sum()),
             physical=int(a["physics"][:-1][flags].sum()),damage=float(amounts[flags].sum()),
             hits=int(np.count_nonzero(amounts[flags]>0)),
             logic=float(a["step_dt"][:-1][flags].sum()))
    need(sum(g["n"] for g in phases.values())==n-1 and sum(b-a for a,b in run)==phases["unresolved"]["n"],"accounting")
    need(math.isclose(sum(g["wall_us"] for g in phases.values())+costs[-1],costs.sum(),rel_tol=1.e-9),"time accounting")
    exposures={}
    for width in SPANS:
        bounds=windows(run,width)
        need(all(a>=0 and b<n and b-a==width for a,b in bounds) and all(b<=d for (_,b),(d,_) in zip(bounds,bounds[1:])),
             "overlapping windows")
        items=[profile(data,width,i,costs) for i,_ in bounds]
        tail=phases["unresolved"]["n"]-len(items)*width
        need(tail==sum((stop-start)%width for start,stop in run), "residual")
        exposures[str(width)]=dict(tail=tail,items=items)
    return dict(controls=n,phases=phases,elapsed_us=float(costs.sum()),
                last=dict(n=1,us=float(costs[-1]),physical=int(a["physics"][-1])),records=exposures,
                longest=max((b-a for a,b in run),default=0),segments=len(run))
