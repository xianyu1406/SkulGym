"""Diagnostic recruitment on observable geometry: a separated foe is already winding up.
Only input feasibility is checked under perturbations. No evaluated controller is loaded.
"""
import random
import numpy as np
import torch
from stress51 import predecessors
from design51 import point,base_state
from common51 import CFG,ROOT,OUT,sha,read,now,write,keyhash,verify,manifest
from batch5 import prepare,legal,L


def candidates():
    rng=random.Random(29236)
    used,centers=predecessors()
    previous=read(OUT/"pressure-programs.json")
    used.update(t["hash"]for t in previous)
    centers=np.vstack([centers,[point(q["state"]) for q in previous]])
    pool=[]
    for _ in range(52000):
        n=rng.randrange(20,61)
        keys=[2]*n+[0]*rng.randrange(1,7)
        for j in range(rng.randrange(3,6)):
            d=rng.choice([0,0,0,1,2])
            count=rng.randrange(1,5)
            keys+=[9+d]+[d]*(count-1)+[0]*(rng.randint(13,25)-count)
        # Move to one side of the pair. A new attack is optional, never force an enemy motion.
        if rng.random()<.4:keys+=[6+rng.choice([1,2])]+[0]*rng.randint(19,32)
        keys+=[rng.choice([1,2])]*rng.randint(3,28)+[0]*rng.randint(1,12)
        if rng.random()<.4:keys+=[9]+[0]*rng.randrange(1,11)
        h=keyhash(keys)
        if h not in used:pool.append(dict(hash=h,keys=keys));used.add(h)
    base=prepare(pool,"cuda",851233,speeds=torch.tensor([[53,57]]*len(pool)))
    selected=[]
    for q,p,w in zip(pool,base[0].cpu().numpy(),base[1].cpu().numpy(),strict=True):
        z=base_state(p,w)
        if z["player"]!=100 or z["dash"] or min(z["hp"])<4 or not 0<z["x"]<6950:continue
        dx=[x-z["x"]for x in z["pos"]]
        k=int(abs(dx[0])>abs(dx[1]))
        foe=1-k
        if z["hp"][k]>15 or not 1<=z["wind"][foe]<=30:continue
        if abs(dx[foe])<1550 or abs(dx[k])>1600 or abs(z["pos"][0]-z["pos"][1])<1900:continue
        # Favor low target HP and a second opponent outside the forward strike.
        r=z["hp"][k]*.6+abs(z["wind"][foe]-17)*.12+max(0,1950-abs(dx[foe]))*.006
        selected.append(q|dict(rank=r,state=z))
    print("geometry",len(selected),flush=True)
    count=len(selected);ok=torch.ones(count,dtype=torch.bool,device="cuda")
    support=torch.zeros(count,dtype=torch.int32,device="cuda")
    for j in range(6):
        delta=(-1,0,1,0,-2,2)[j]
        tasks=[q|dict(keys=q["keys"][:len(q["keys"])+delta] if delta<0 else q["keys"]+[0]*delta)for q in selected]
        b=prepare(tasks,"cuda",81060+j)
        s,w,_=b
        ok&=legal(b)
        near=(s[:,L.X]-s[:,L.X2]).abs()<(s[:,L.X]-s[:,L.BX]).abs()
        low=torch.where(near,s[:,L.HP2],s[:,L.BHP])
        phase=torch.where(near,w[:,2],w[:,12]);dx=(torch.where(near,s[:,L.BX],s[:,L.X2])-s[:,L.X]).abs()
        support+=((low<=13)&(dx>=1450)&(phase>0)&(phase<34)).int()
    keep=[]
    for i in sorted(range(count),key=lambda j:selected[j]["rank"]-2*int(support[j])):
        if not ok[i]:continue
        q=selected[i]
        v=point(q["state"])
        if (np.abs(centers-v)<1).all(1).any():continue
        centers=np.vstack([centers,v])
        n=len(keep)
        keep.append(q|dict(name=f"follow-{n}",split="handover",group="handover",support=int(support[i]),seed=(223,237,401,387,148,59)[n]))
        if len(keep)==6:break
    return keep


def seal():
    if (OUT/"handover-lock.json").exists():raise FileExistsError("already sealed")
    plan=candidates()
    assert len(plan)>=4
    print("starts",[(c["name"],c["support"],c["state"]["hp"],c["state"]["wind"])for c in plan])
    rng=random.Random(12317);order=[]
    for rep in (1,2,3):
        block=[dict(name=q["name"],hash=q["hash"],seed=q["seed"],group="handover",rep=rep,
            arm=p,policy=p,cohort="handover",lead=0,limit=104 if p=="idle"else 720)
             for q in plan for p in ("active","near","warning","guard","idle")]
        rng.shuffle(block);order.extend(block)
    write(OUT/"handover-programs.json",plan);write(OUT/"handover-order.json",[q|dict(id=i)for i,q in enumerate(order)])
    original=verify()
    files=[OUT/"handover-programs.json",OUT/"handover-order.json",ROOT/"calibration/v51/opportunity51.py",
           ROOT/"calibration/v51/live_handover.py",OUT/"freeze.json"]
    write(OUT/"handover-lock.json",dict(locked=now(),sim_seeds=[823690,823691,823692],files=original["files"]|manifest(files),
         low=original["low"],selectors=original["selectors"],reason="Support for already-winding survivors. No policy filtering or blind-pool replacement."))
if __name__=="__main__":seal()
