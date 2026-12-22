"""Generic early encounter and market exposure accounting on observed states."""
from collections import Counter,defaultdict
from statistics import mean
import math
import numpy as np
from defense_clock import LIVE,TERMINAL,DASH,SWAP,ATTACK,INJURY,READY,HOSTILE,COVER,edges,require
NAMES='domain hp max_hp barrier gross output move opening local_target horizontal kills'.split()

def segment(signals,s,new,begin,end):
    """[begin, end) includes the transition to end. No game beyond end is required."""
    x=signals
    require(0<=begin<end<len(s) and len(x['domain'])>end and (int(s[begin])&LIVE),'segment clock')
    mask=(s[begin:end]&LIVE)!=0;n=int(mask.sum())
    require(n>0,'empty span')
    room=x['domain'];domain=room[begin:end]==room[begin+1:end+1]
    ok=mask&domain&((s[begin+1:end+1]&(LIVE|TERMINAL))!=0)
    loss=np.diff(x['gross'][begin:end+1].astype('f8'));dealt=np.diff(x['output'][begin:end+1].astype('f8'))
    require(np.all(loss>=0)and np.all(dealt>=0),'nonmonotone counters')
    hit=ok&(loss>.25)
    commands=new[begin:end];cover=(s[begin:end]&COVER)!=0
    out=dict(active=n,elapsed=end-begin,unavailable=end-begin-n,
        opening_hp=float(x['hp'][begin]),opening_max=float(x['max_hp'][begin]),opening_barrier=float(x['barrier'][begin]),
        ending_hp=float(x['hp'][end]),ended_lethal=bool(s[end]&TERMINAL),ending_max=float(x['max_hp'][end]),
        raw_loss=float(loss.sum()),loss=float(loss[ok].sum()),loss_minute=float(loss[ok].sum())*3600/n,
        hits=int(hit.sum()),protected_before_hit=int(np.sum(hit&cover)),ready_before_hit=int(np.sum(hit&((s[begin:end]&READY)>0))),
        raw_output=float(dealt.sum()),output=float(dealt[ok].sum()),output_minute=float(dealt[ok].sum())*3600/n,
        move_inputs=int(np.sum(mask&(x['move'][begin:end]>0))),moved=int(np.sum(ok&(np.abs(np.diff(x['horizontal'][begin:end+1]))>.01))),
        kills=float(x['kills'][end]-x['kills'][begin]),dash=int(np.sum(mask&((commands&DASH)>0))),
        swap=int(np.sum(mask&((commands&SWAP)>0))),covered=int(np.sum(mask&cover)),attack_active=int(np.sum(mask&((s[begin:end]&ATTACK)>0))))
    out['loss_relative']=out['loss']/out['opening_max']if out['opening_max']>0 else None
    candidates=np.flatnonzero(mask&(x['opening'][begin:end]>0))+begin
    out.update(opportunity_ticks=len(candidates),other_active_ticks=n-len(candidates))
    last=-100;token=None;windows=[];worked=attempted=0
    for raw in candidates:
        t=int(raw);target=(room[t],x['local_target'][t])
        if t-last>6 or token!=target:windows.append(t)
        last=t;token=target
    for t in windows:
        if t+6>end or not np.all(s[t:t+7]&LIVE)or not np.all(room[t:t+7]==room[t]):continue
        worked+=1
        if np.any(s[t:t+6]&ATTACK):attempted+=1
    out.update(opportunities=len(windows),visible=worked,unobserved=len(windows)-worked,used=attempted,
               request_share=attempted/worked if worked else None,
               active_opportunity_share=len(candidates)/n)
    return out

def analyze(a,early):
    # 'early' is the smallest excerpt spanning the two planned intervals.
    controls=len(a)-1;new=edges(a)
    candidates=np.flatnonzero((a[:controls]&(LIVE|HOSTILE))==(LIVE|HOSTILE))
    if len(candidates)==0:
        require(not len(early),'unexpected opening data')
        return {'entry':None}
    start=int(candidates[0]);u=a[start:];n=controls-start
    live=np.flatnonzero(u[:-1]&LIVE)
    budget=int(live[1799]+1)if len(live)>=1800 else n
    room=early[:,0];change=np.flatnonzero(room!=room[0])
    first=int(change[0])if len(change)else n
    require(first>0 and len(early)==1+max(first,budget) and np.isfinite(early).all(),'opening slice')
    x={k:early[:,j]for j,k in enumerate(NAMES)}
    return dict(entry=start,first_progressed=bool(len(change)),enough_budget=len(live)>=1800,
        encounter=segment(x,u,new[start:],0,first),budget=segment(x,u,new[start:],0,budget))

def exposure(rows):
    rooms=rows['domains'];decisions=rows['messages']
    visible=[x for x in decisions if x['market']]
    require(all(a['time']<=b['time'] for a,b in zip(decisions,decisions[1:])),'message clock')
    prices=[(p['gold'],q)for p in visible for q in p['positive_prices']]
    require(all(q>0 for gold,q in prices),'positive gold prices')
    spending=sum(max(0,a['gold']-b['gold'])for a,b in zip(visible,visible[1:])if a['domain']==b['domain'])
    domains={x['domain']for x in rooms if x['market']};quoted={x['domain']for x in visible}
    first=min(domains|quoted,default=None)
    front=[x for x in visible if x['domain']==first]
    return dict(market=int(bool(domains|quoted)),room=int(bool(domains)),message=int(bool(quoted)),
        discrepancy=domains!=quoted,first_domain=first,first_gold=front[0]['gold']if front else None,
        quoted=int(bool(prices)),affordable=int(any(x>=q for x,q in prices)),
        priced_intent=int(any(x['priced_action'] for x in visible)),spending=spending,
        observed_spend=int(spending>0),positive_quotes=len(prices),
        start_choice=rows['start_choice'],end_gold=rows['end_gold'],healing=rows['healing'])

def strata(plan,records,draws=10000,seed=613182):
    """Compare zero and full on common strata. Keep missing cells unconstrained."""
    by=defaultdict(lambda:defaultdict(list))
    require(set(records)<=set(plan),'unregistered condition')
    for key,row in plan.items():
        by[(row['tier'],row['wallet'])][row['traits']].append(key)
    cells=[];deltas=[];low=[];high=[]
    for group,r in sorted(by.items()):
        if not r['zero']or not r['full']:continue
        z=dict(tier=group[0],wallet=group[1])
        for tag in ('zero','full'):
            a=[records[k] for k in r[tag] if k in records]
            require(all(v in (0,1)for v in a),'market outcome')
            z[tag]=dict(total=len(r[tag]),observed=len(a),reached=sum(a))
            z[tag]['min']=sum(a)/len(r[tag])
            z[tag]['max']=(sum(a)+len(r[tag])-len(a))/len(r[tag])
            z[tag]['mean']=mean(a) if a else None
        s=z['zero'];t=z['full']
        z['minimum']=s['min']-t['max'];z['maximum']=s['max']-t['min']
        low.append(z['minimum']);high.append(z['maximum'])
        if s['mean']is not None and t['mean']is not None:
            z['delta']=s['mean']-t['mean'];deltas.append(z['delta'])
        else:z['delta']=None
        cells.append(z)
    boot=None
    if len(deltas)>1 and draws:
        q=np.random.default_rng(seed).choice(deltas,size=(draws,len(deltas))).mean(axis=1)
        boot=np.quantile(q,[.025,.975]).tolist()
    return dict(strata=len(cells),comparable=len(deltas),macro_delta=mean(deltas)if deltas else None,
        plan_lower=mean(low)if low else None,plan_upper=mean(high)if high else None,bootstrap=boot,cells=cells)
