"""Budget for immediate stat gains and expensive survivability levels in future runs.
All prices and preconditions come from the local level table. This is a utility model,
not an estimate of the true probability of winning.
"""
from __future__ import annotations
import math
from pilot.invest import frontier,pick,profile
def curves(data,dm,style,upper):
    r,group=profile(data['contexts'],dm,style)
    stats=group.get('rates')or data['contexts'].get('auto',{}).get('rates',{})
    magic=max(.05,min(.95,r[0]))
    health=max(100,float(stats.get('capacity',210)))
    physical=max(1,float(stats.get('physicalPower',3.6)))
    magical=max(1,float(stats.get('magicPower',3.6)))
    # Blend basic loadout and mid-run multipliers. A raw point has less
    # effect on percentage gain once attack bonuses are already stacked.
    p=.5+.5*physical;m=.5+.5*magical
    swapped=max(.15,r[1]);safety=max(.1,r[3])
    ramp=lambda coefficient,share=1:lambda n:share*math.log1p(n*coefficient)
    basis=[
       ramp(.06/m,magic),ramp(.04,.42*swapped),ramp(.30,.44*r[2]),
       ramp(10*max(.35,4.4*safety)/health,1.36),
       ramp(.06/p,1-magic),ramp(5/(.55*100+.45*health)),
       lambda n:-math.log(1-.1*n*r[6]),
       ramp(.30,.92),
       ramp(.005),ramp(.04,.23*r[9]),ramp(.10,.72*r[10]),ramp(.125,.63)]
    return [tuple(fun(n)for n in range(cap+1))for fun,cap in zip(basis,upper,strict=True)]
def restrict(data,weights,base,upper):
    costs=[x[:n]for x,n in zip(data['costs'],upper,strict=True)]
    levels=[x[:n+1]for x,n in zip(weights,upper,strict=True)]
    return frontier(costs,levels,base)
def plan(data,dm,style,old,upper,history,balance,reserve,limit):
    weights=curves(data,dm,style,upper)
    every=restrict(data,weights,old,upper)
    today=balance-reserve
    direct,gap=pick(every,today)
    episodes=history.get('episodes',0);income=max(0,history.get('income',0))
    # Treat occasional poor runs conservatively. Do not spend a predicted
    # future income, only compare what waiting would permit.
    earned=round(income/max(1,episodes))
    addition=min(7500,max(0,round(.79*earned)))
    if limit is not None:addition=min(addition,limit)
    backup={direct.levels:direct}
    scenarios=[round(inc*addition)for inc in (.45,1,1.55,2.25)]
    for inc in scenarios:
        desired,_=pick(every,today+inc)
        if desired.levels==direct.levels:continue
        now,_=pick(restrict(data,weights,old,desired.levels),today)
        backup[now.levels]=now
    def value(q):
        future=restrict(data,weights,q.levels,upper)
        following=0
        for money in scenarios:
            allowance=today+money-q.spent
            if limit is not None:allowance=min(limit,allowance)
            plan,_=pick(future,allowance)
            following+=q.gain+plan.gain
        return q.gain+.85*following/len(scenarios)
    best=max(backup.values(),key=lambda q:(value(q),-q.spent))
    return best,gap,dict(strategy=2,estimated=addition,branches=len(backup),deferred=direct.spent-best.spent)
