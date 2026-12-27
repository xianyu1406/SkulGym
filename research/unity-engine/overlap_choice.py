"""Pick a live, measured launch profile. This module has no game or OS dependencies."""
import math
from collections import defaultdict
from launch_impact import paired
from capacity_choice import choose

def require(yes,msg):
    if not yes:raise ValueError(msg)
def offers(costs,raw,case):
    """Pair each candidate with its own serialized comparator at the same width."""
    records=defaultdict(list)
    for group in raw:
        if group['profile']!=case:continue
        records[group['width']].append(group)
    seen=set();out=[]
    for cell in costs['cells']:
        if cell['case']!=case:continue
        n=cell['width']
        require(n in records and n not in seen,'unobserved configuration')
        seen.add(n)
        batch=records[n]
        summary=paired([dict(width=n,case=case,depth=r['signature']['depth'],
             **{k:r['measurements'][k]for k in ('steps','active','inclusive','rate','cold','cpu_per10k','p99','peak','aggregate_peak')})for r in batch])
        require(summary==cell,'reconstruction')
        for d,method in ((1,'serialized'),(3,'overlapped')):
            m=[r['measurements']for r in batch if r['signature']['depth']==d]
            require(len(m)==2 and all(a['finished'] and a['inputs']==cell['steps'] and not a['page_growth']and
                not a['alarms'] and a['slots']==n for a in m),'two complete batches')
            good=bool(d==1 or costs['support']and cell['ratios']['cold']>=1.05 and cell['ratios']['rate']>=.88)
            out.append(dict(width=n,depth=d,case=case,qualified=good,problems=[],batches=len(m),
               active_hz=cell[method]['active_rate'],cold_hz=cell[method]['inclusive_rate'],
               cpu10k=sum(a['cpu_per10k']for a in m)/2,p99=max(a['p99']for a in m),
               group_private=max(a['aggregate_peak']for a in m),floor_rate=min(a['rate']for a in m),
               floor_cold=min(a['cold']for a in m),evidence=costs['raw'],outside_s=cell[method]['other_s']))
    require(set(records)==seen and seen,'workloads')
    return out
def combine_repeats(rows):
    """Use both balanced repeats. Do not keep the faster run or duplicate evidence."""
    groups=defaultdict(list)
    for r in rows:
        require(not r['problems']and r['batches']==2,'validation before live filtering')
        groups[r['case'],r['width'],r['depth']].append(r)
    output=[]
    for key,pair in groups.items():
        require(len(pair)<=2 and len({r['evidence']for r in pair})==len(pair)and
                len({r['experiment']for r in pair})==len(pair),'reused measurement')
        v=pair[0].copy()
        if len(pair)>1:
            for k in ('active_hz','cold_hz'):
                v[k]=math.exp(sum(math.log(r[k])for r in pair)/len(pair))
            for k in ('cpu10k','outside_s'):v[k]=sum(r[k]for r in pair)/len(pair)
            for k in ('p99','group_private'):v[k]=max(r[k]for r in pair)
            for k in ('floor_rate','floor_cold'):v[k]=min(r[k]for r in pair)
            for k in ('evidence','experiment'):v[k]=[r[k]for r in pair]
            v['qualified']=all(r['qualified']for r in pair)
            v['batches']=sum(r['batches']for r in pair)
        output.append(v)
    return output

def rank(rows,goal,limit):
    require(goal in ('cold','throughput')and type(limit)is int and 3<=limit<=8,'options')
    require(rows and len({p['case']for p in rows})==1 and
        all(p['batches']in (2,4) and p['depth']in(1,3)and p['width']>=3 and
           0<p['floor_cold']<=p['floor_rate'] and
           0<p['floor_rate']<=p['active_hz']*(1+1e-10)and
           math.isfinite(p['outside_s'])and p['outside_s']>=0 for p in rows),'receipts')
    result=choose(rows,goal,limit)
    if result is None:return None
    # Also compute ranking by lower of two repeats. Switching profiles based
    # on these small samples remains a decision under uncertainty.
    lower=[dict(p,active_hz=p['floor_rate'],cold_hz=p['floor_cold'])for p in rows]
    conservative=choose(lower,goal,limit)
    a=result['choice'];b=conservative['choice']
    return dict(**result,minimum_based=dict(width=b['width'],depth=b['depth']),
        stable_selection=bool((a['width'],a['depth'])==(b['width'],b['depth'])))
