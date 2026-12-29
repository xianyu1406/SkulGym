"""Short-horizon ranking from visible geometry. IDs and actions chosen later are excluded."""
from __future__ import annotations
from collections import Counter
import math
import numpy as np

H=8
PENALTY=10.
MODELS=("rate","shapes","self","body","velocity")


def check(x,msg):
    if not x:raise ValueError(msg)


def label(states,terminal,t):
    room=states[t]["room"]
    hurt=life=False;age=0;end="full"
    for offset in range(1,H+1):
        j=t+offset
        if j>=len(states):
            if j==len(states) and terminal["status"]in ("death","victory"):
                b=terminal["end"];end=terminal["status"]
            else:return None,"truncated"
        else:
            b=states[j]
            if b["sampled"]!=262143 or b["held"]!=states[j-1]["mask"]:return None,"missing"
        if b["room"]!=room:end="room";break
        if offset>=3 and b["taken"]>states[j-1]["taken"]:
            hurt=True
            life|=b["hp"]<states[j-1]["hp"]
        age=offset
        if b["hp"]<=0 or end!="full":break
    return (int(hurt),int(life),age),end


def gap(x,y,w,h):
    return math.hypot(max(0,abs(x)-w),max(0,abs(y)-h))


def proximity(distance):
    return 1./(1+max(0,distance))


def features(s):
    b=s["body"];d=s["dynamics"];life=s["life"];risks=s["risks"];units=s["units"]
    x=b["x"];y=b["y"]+b["height"]*.5
    fw=b["width"];fh=b["height"]*.5
    forward=b["facing"];last=s["prior"]
    direction=(1 if last&3==2 else -1 if last&3==1 else 0)
    walk=d["walk"]if b["floor"]>=0 else d["air"]
    # Distances to known active time windows, independent of the future keys.
    exposure=[];early=[];moving=[];powers=[]
    for z in risks:
        w=z["w"]+fw;h=z["h"]+fh
        for t in range(max(1,z["start"]),min(H,z["end"])+1):
            dx=z["x"]+t*z["vx"]-x;dy=z["y"]+t*z["vy"]-y
            v=gap(dx,dy,w,h)
            exposure.append(v)
            if t>=3:early.append(v)
            advancing=gap(dx-direction*walk*t,dy-b["vy"]*t,w,h)
            moving.append(advancing)
            powers.append(z["amount"]*proximity(v))
    def close(v):return proximity(min(v))if v else 0.
    hvals=dict(visible=float(bool(risks)),log_count=math.log1p(len(risks)),in_time=float(bool(exposure)),
        static_closeness=close(exposure),early_closeness=close(early),inside=float(any(k<=0 for k in early)),
        hits=sum(k<=0 for k in early),peak=max(powers,default=0.))
    own=dict(prior_forward=direction*forward,attack=float(bool(last&448)),swap=float(bool(last&512)),
        held_move=float(bool(direction)),past_jump=float(bool(last&16)),prior_dash=float(bool(last&32)),
        ground=float(b["floor"]>=0),free_jump=float(life["canJump"]),air=b["airLeft"],vy=b["vy"],width=fw,height=fh,
        walk=walk,shield=math.log1p(life["shield"]),hp=math.log1p(life["hp"]),
        advancing_threat=close(moving),forward_overlap=float(any(k<=0 for k in moving)))
    targets=[]
    for unit in units:
        px=unit["x"]-x;py=unit["y"]+.5*unit["height"]-y
        width=fw+unit["half"];height=fh+.5*unit["height"]
        distance=gap(px,py,width,height)
        active=not unit["hidden"]
        closest=proximity(distance)
        same=float(b["floor"]>=0 and unit["deck"]==b["floor"])
        approach=direction*px>0
        vx,vy=unit["vx"],unit["vy"]
        norm=math.hypot(px,py)
        closing=-(px*vx+py*vy)/max(norm,1e-6)
        delay=min(gap(px+i*vx,py+i*vy,width,height)for i in (3,5,8))
        carry=min(gap(px+i*(vx-walk*direction),py+i*(vy-b["vy"]),width,height)for i in (3,5,8))
        targets.append((distance,closest,px,py,width,height,active,same,approach,vx,vy,closing,delay,carry))
    check(targets,"no actors")
    near=min(targets,key=lambda z:z[0])
    body=dict(first=targets[0][1],present=math.log1p(len(units)),nearest=near[1],
        ahead=near[1]*float(near[2]*forward>0),toward=near[1]*int(near[8]),above=near[1]*int(near[3]>0),
        xgap=proximity(abs(near[2])-near[4]),ygap=proximity(abs(near[3])-near[5]),
        width=near[4],height=near[5],open=float(near[6]),on_floor=near[7],
        touch=sum(z[0]<=0 for z in targets),local=sum(z[1]**2 for z in targets),
        near_active=max([z[1]for z in targets if z[6]]or[0.]),
        overlap_active=sum(bool(z[6])and z[0]<=0 for z in targets))
    velocity=dict(velocity_x=near[9]*forward,velocity_y=near[10],closing=near[11],
        speed=math.hypot(near[9],near[10]),local_inward=max(z[11]*z[1]for z in targets),
        total_inward=sum(max(0.,z[11])*z[1]for z in targets),predicted=close([z[12]for z in targets]),
        predicted_move=close([z[13]for z in targets]),body_close_delta=max(proximity(z[12])-z[1]for z in targets))
    return {k+"."+str(j):float(value)for k,block in zip(MODELS[1:],(hvals,own,body,velocity),strict=True)for j,value in block.items()}


def extract(snapshots,states,terminal):
    eligible=[];keys=None;counts=Counter();last=-H
    for x in snapshots:
        counts["decisions"]+=1
        t=x["t"]
        check(t%6==0 and t>=last+6 and states[t]["room"]==x["geometry"]["room"],"cadence")
        last=t
        if not x["result"]["valid"]or not x["body"]["canDash"]:counts["unavailable"]+=1;continue
        z,status=label(states,terminal,t)
        counts[status]+=1
        if z is None:continue
        feats=features(x)
        if keys is None:keys=list(feats)
        check(list(feats)==keys and all(math.isfinite(v)for v in feats.values()),"feature shape")
        eligible.append([t,*z,*feats.values()])
    return np.asarray(eligible,dtype=np.float64),keys,dict(counts)


def sigmoid(x):return np.exp(-np.logaddexp(0.,-x))


def train(x,y,names,method):
    use=[i for i,k in enumerate(names) if k.split(".")[0]in MODELS[1:MODELS.index(method)+1]]
    check(len(x)==len(y)>0 and 0<sum(y)<len(y),"training rate")
    if not use:return dict(method=method,columns=[],rate=float(np.mean(y)),n=len(y))
    mu=np.mean(x[:,use],axis=0);sigma=np.std(x[:,use],axis=0)
    active=sigma>1e-7;mu=mu[active];sigma=sigma[active];columns=np.array(use)[active].tolist()
    z=np.column_stack([np.ones(len(y)),np.clip((x[:,columns]-mu)/sigma,-6.,6.)])
    weight=np.zeros(z.shape[1]);weight[0]=math.log(float(np.mean(y)/(1-np.mean(y))))
    regularizer=np.full(z.shape[1],PENALTY);regularizer[0]=0.
    def loss(w):
        u=z@w
        return float(np.sum(np.logaddexp(0,u)-y*u)+.5*np.sum(regularizer*w*w))
    for step in range(70):
        yhat=sigmoid(z@weight)
        gradient=z.T@(yhat-y)+regularizer*weight
        if np.max(np.abs(gradient))<1e-7:break
        h=z.T@((yhat*(1-yhat))[:,None]*z)+np.diag(regularizer)
        search=np.linalg.solve(h,gradient);old=loss(weight)
        factor=1.
        while factor>2**-24 and loss(weight-factor*search)>old+1e-10:factor*=.5
        check(factor>2**-24,"descent")
        weight-=factor*search
    check(np.max(np.abs(gradient))<1e-5,"fit tolerance")
    return dict(method=method,columns=columns,n=len(y),mean=mu.tolist(),std=sigma.tolist(),
        weights=weight.tolist(),steps=step,loss=loss(weight),tolerance=float(np.max(np.abs(gradient))))


def predict(x,p):
    if not p["columns"]:return np.full(len(x),p["rate"])
    z=np.clip((x[:,p["columns"]]-p["mean"])/p["std"],-6,6)
    w=p["weights"]
    return sigmoid(z@w[1:]+w[0])

def budget(values,share=.05):
    check(0<share<=1 and len(values)>0,"score count")
    quota=share*len(values)
    order=np.sort(values)[::-1]
    mark=float(order[int(math.ceil(quota))-1])
    high=int(np.sum(values>mark));tied=int(np.sum(values==mark))
    return dict(cut=mark,fraction=(quota-high)/tied)


def count(p,y,cut):
    high=p>cut["cut"];equal=p==cut["cut"]
    mass=float(high.sum()+equal.sum()*cut["fraction"])
    joint=float(y[high].sum()+y[equal].sum()*cut["fraction"])
    return dict(mass=mass,weighted_hits=joint,coverage=joint/float(y.sum())if y.sum()>0 else None,
                precision=joint/mass if mass else None)


def metrics(p,y,cut):
    check(len(y)==len(p)and np.all(np.isfinite(p))and np.all((p>=0)&(p<=1))and np.all((y==0)|(y==1)),"outcomes")
    if not len(y):return dict(n=0)
    order=np.argsort(-p,kind="stable");s=p[order];r=y[order]
    ends=np.where(np.r_[s[:-1]!=s[1:],True])[0]
    n=r.sum();hits=np.cumsum(r)[ends]
    ap=float(np.sum(hits/(ends+1)*np.diff(np.r_[0.,hits]))/n)if n else None
    return dict(n=len(y),hits=int(n),rate=float(np.mean(y)),mean=float(np.mean(p)),ap=ap,
         brier=float(np.mean((y-p)**2)),fixed=count(p,y,budget(p)),training=count(p,y,cut))
