"""Within-seed repeat diagnostics. A trial is not an independent seed."""
from collections import Counter
from math import sqrt,ceil
from statistics import mean,median,variance
from itertools import combinations
import random,json,hashlib
def ci(data,seed=605718,n=10000):
    if len(data)<2 or min(data)==max(data):return None
    k=len(data);rng=random.Random(seed)
    dist=sorted(sum(rng.choices(data,k=k))/k for _ in range(n))
    return [dist[ceil(.025*n)-1],dist[ceil(.975*n)-1]]
def wilson(count,n):
    if not n:return None
    z=1.959964;v=count/n;w=1+z*z/n;m=(v+z*z/(2*n))/w;h=z*sqrt(v*(1-v)/n+z*z/(4*n*n))/w
    return [max(0,m-h),min(1,m+h)]
def rate(r,key):
    return r[key]*3600/max(1,r['combat_frames']+r['free_frames'])
def per_seed(rows,key='win'):
    return [variance(float(x[key])for x in row)for row in rows.values()if len(row)>1]
def compute(records,comparisons,final):
    earlier={};scope={};acc={}
    for z in records:
        assert z['verified']and z['probes']>0 and z['matched']==z['probes']and z['status']in('death','victory','limit','stalled')
        cc=z['case'];key=z['group']
        assert key not in scope.setdefault(cc,{})
        scope[cc][key]=z
        assert earlier.setdefault(cc,z['scenario'])==z['scenario']
        acc.setdefault(key,[]).append(z)
    if final:
        assert len(scope)==12 and len(records)==60 and all(set(g)=={'source','off_source','nnf1','nnf2','nnnon1'}for g in scope.values())
        assert len({x['seed']for x in records})==12
    full={k:[v[t]for t in ('source','nnf1','nnf2')] for k,v in scope.items()if all(i in v for i in ('source','nnf1','nnf2'))}
    raw=per_seed(full);n=len(full)
    all_cross=[]
    for k,v in full.items():
        weights=[x['win']for x in v];q=(sum(weights)>0 and sum(weights)<len(weights))
        all_cross.append(dict(case=k,flipped=q,win=sum(weights),span=max(z['bosses']for z in v)-min(z['bosses']for z in v),
            max_difference=max(z['inputs']for z in v)-min(z['inputs']for z in v)))
    people={k:dict(n=len(v),wins=sum(int(r['win'])for r in v),mean_bosses=mean(r['bosses']for r in v),
         mean_play=mean(r['play_seconds']for r in v),mean_rate=mean(rate(r,'taken')for r in v),
         weighted_harm=sum(r['taken']for r in v)*3600/max(1,sum(r['combat_frames']+r['free_frames']for r in v)),
         weighted_output=sum(r['damage']for r in v)*3600/max(1,sum(r['combat_frames']+r['free_frames']for r in v)),
         dashes=sum(r['defensive_dashes']for r in v),
         seconds=sum(r['wall_seconds']for r in v),trials=dict(Counter(r['status']for r in v)))for k,v in acc.items()}
    summary={}
    for k in ('new_vs_new','old_vs_new','old_vs_off_old','oldoff_vs_newoff','new_vs_off','old_vs_new2'):
        group=[r for r in comparisons if r['contrast']==k]
        if not group:continue
        size=len(group);flips=sum(r['changed']for r in group)
        median_or_none=lambda x:median(x)if x else None
        vals=[r['first_key']for r in group if r['first_key']is not None]
        t=[r['win_diff']for r in group]
        summary[k]=dict(n=size,flips=flips,discordant=flips/size,interval=wilson(flips,size),mean_diff=mean(t),
            n_first=len(vals),identical=sum(r['all_actions']for r in group),median_first=median_or_none(vals),
            before_play=sum(r['before_first_play']is True for r in group),same_route=sum(r['same_room_sequence']for r in group),
            damage_absolute=median_or_none([abs(r['harm_delta'])for r in group]),offense_absolute=median_or_none([abs(r['damage_delta'])for r in group]),
            conditional_time_diff=median_or_none([abs(r['duration_delta'])for r in group if r['both_win']]),
            var=variance(t)if len(t)>1 else None,places=dict(Counter(r['where']for r in group)))
    return dict(final=final,profiles=people,comparisons=summary,triples=n,fluctuating=sum(1 for x in all_cross if x['flipped']),
        seed_variation=all_cross,within_full_var=mean(raw)if n else None,
        average_within_discordance=2*mean(raw)if n else None,cluster_ci=ci([2*q for q in raw])if n else None,
        repeated_seconds=sum(d['wall_seconds']for d in records if d['group'].startswith('nn')),
        matched=sum(r['matched']for r in records if r['group'].startswith('nn')),
        probe_count=sum(r['probes']for r in records if r['group'].startswith('nn')),
        new_n=sum(r['group'].startswith('nn')for r in records))
if __name__=='__main__':
    from pathlib import Path
    base=Path(__file__).resolve().parent
    get=lambda n:json.loads((base/n).read_bytes())
    v=get('analysis.json')
    assert compute(get('rows.json'),get('pairs.json'),v['final'])==v
    print('PASS',v['new_n'],v['triples'],v['fluctuating'])
