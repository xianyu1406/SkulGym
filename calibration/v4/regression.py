"""Re-run frozen V3.5 policies beyond first HP contact. Not V4 evaluation data."""
import csv
import json
import sys
from pathlib import Path
import numpy as np
import torch

from skulgym import Rules,SkulGym,layout as L
from skulgym.first_hit.task import prepare,features
from skulgym.first_hit.interface import ACTIONS,controller,numpy_policy
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"reports-v4"

def run(out=OUT):
    original=ROOT/"reports-v3.5"
    spec=json.loads((ROOT/"configs/v3.5/protocol.json").read_text())
    settings=json.loads((original/"evaluation.json").read_text())["params"]
    cases=spec["holdout"]
    rows=cases*2
    c=Rules.load(ROOT/"configs/v3.5/ent.json")
    env=SkulGym(len(rows),"cpu",config=c,reuse_buffers=True)
    bank,ids=prepare(rows,"cpu")
    s=env.state
    s.copy_(bank)
    old=s[:,L.X].clone(); span=torch.zeros_like(ids); prev=span-1
    ac=torch.tensor(ACTIONS)
    hp=torch.where(ids==0,L.BHP,L.HP2)
    ix=torch.arange(len(rows))
    actions=[];states=[];events=[]
    with np.load(original/"training/actor.npz") as w:weights=dict(w)
    for j in range(720):
        if j%4==0:
            obs=features(s,ids,old,span,prev,ac).numpy()
            codes=torch.tensor([controller("ppo" if k<9 else "rule",o,j//4,None,settings,weights)[0] for k,o in enumerate(obs)])
            old=s[:,L.X].clone();span.fill_(4);prev=codes
        a=codes if j%4==0 else codes%3
        actions.append(a)
        states.append(s.clone())
        _,_,t,u,info=env.step(a)
        events.append(torch.stack([info["events"][:,2],info["taken"],t.long(),s[ix,hp]],dim=1))
    states.append(s.clone())
    st=torch.stack(states).numpy(); ev=torch.stack(events).numpy(); acts=torch.stack(actions).numpy()
    result=[]
    for i,r in enumerate(rows):
        s=st[:,i]; y=ev[:,i]
        def first(v,offset=1):
            idx=np.flatnonzero(v)
            return int(idx[0])+offset if len(idx) else None
        death=first((y[:,3]<=0)|(y[:,2]!=0))
        end=death or 720
        hit=np.flatnonzero(y[:end,0]&(1<<int(ids[i])))+1
        timer=s[:end+1,[L.ENEMY_T,L.ENEMY2_T]]
        result.append(dict(policy="ppo" if i<9 else "rule",name=r["name"],first=int(hit[0]) if len(hit) else None,
            last=int(hit[-1]) if len(hit) else None,wind=first((timer[1:]==c.enemy_period).any(1)),
            cast=first((timer[1:]==c.enemy_period-c.enemy_wind).any(1)),contact=first(s[1:end+1,L.E_ATTEMPT]>0),
            hurt=first(y[:end,1]>0),kill=death,end=end,hits=len(hit),loss=int(y[:end,1].sum()),
            health=int(y[end-1,3]),idle_tail=int((acts[max(end-120,0):end,i]==0).sum()),safe=bool(death and not y[:end,1].sum())))
    with (OUT/"SkulGym-V35-extended-sim.csv").open(encoding="utf-8-sig") as f:ref=list(csv.reader(f))[1:]
    for v,row in zip(result,ref,strict=True):
        assert v["name"]==row[2] and v["policy"]==row[1]
        for k,value in zip(["first","last","wind","cast","contact","hurt","kill","end","hits","loss"],row[3:13],strict=True):
            if v[k]!=(int(value) if value else None): print("difference",v["name"],k,v[k],value)
    (out/"legacy.json").write_text(json.dumps(result,indent=2))
    for name in ("ppo","rule"):
        group=[x for x in result if x["policy"]==name]
        print(name, sum(bool(x["kill"]) for x in group),sum(x["safe"] for x in group),sum(bool(x["cast"]) for x in group),[(x["name"],x["health"],x["idle_tail"])for x in group if not x["kill"]])
if __name__=="__main__":run()
