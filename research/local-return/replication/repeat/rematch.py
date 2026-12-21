"""Finite rematching sensitivity on repeated paired outcomes.

Enumerate every choice of ONE observed run per side within each independent
unit via convolution. This is descriptive sensitivity to the selected replicate.
It is not a new rollout, a confidence interval or evidence of exchangeability.
"""
from collections import Counter,defaultdict
from statistics import mean,variance,median
from math import prod,ceil
from itertools import product
import json,hashlib,sys
from pathlib import Path
from rep_metrics import ci

def PMF(episodes):
    mass=Counter({0:1});ways=1
    for left,right in episodes:
        if not left or not right:raise ValueError('each unit needs both interventions')
        if not all(v in (0,1)for v in (*left,*right)):raise ValueError('binary outcomes only')
        diffs=Counter(int(a)-int(b)for a in left for b in right)
        nxt=Counter()
        for x,v in mass.items():
            for y,k in diffs.items():nxt[x+y]+=v*k
        mass=nxt;ways*=len(left)*len(right)
    if not episodes or sum(mass.values())!=ways:raise ValueError('count')
    return dict(sorted(mass.items())),ways
def summarize(data):
    n=len(data)
    if n<2:raise ValueError('at least two independent units required')
    mass,ways=PMF(data)
    points=[mean(a)-mean(b)for a,b in data]
    p=sum(i*k for i,k in mass.items())/ways/n
    if abs(p-mean(points))>1e-10:raise ValueError('mass or mean')
    def percentile(z):
        count=0
        for qty,h in mass.items():
            count+=h
            if count/ways>=z:return qty/n
    within={}
    for j,label in enumerate(('full','off')):
        rows=[z[j]for z in data]
        if min(len(x)for x in rows)<2:continue
        noise=[variance(x) for x in rows]
        v=variance([mean(x)for x in rows])
        between=v-mean([s/len(x)for s,x in zip(noise,rows)])
        within[label]=dict(episode_counts=[len(k)for k in rows],agreement=mean(1-2*u for u in noise),
          turnover=sum(len(set(r))>1 for r in rows),mean_win=mean(mean(r)for r in rows),
          within_variance=mean(noise),variance_of_means=v,between_method_of_moments=between)
    return dict(independent_units=n,combinations=ways,weighted_difference=p,resampled_units=ci(points,741023),mass=mass,
          negative=sum(v for k,v in mass.items()if k<0)/ways,positive=sum(v for k,v in mass.items()if k>0)/ways,
          tied=mass.get(0,0)/ways,minimum=min(mass)/n,maximum=max(mass)/n,center_95=[percentile(.025),percentile(.975)],
          within=within)
def derive(rows):
    units=defaultdict(dict);seen=set()
    for x in rows:
        if x['case']not in units:
            if x['seed']in seen:raise ValueError('repeated initial seed under different IDs')
            seen.add(x['seed'])
        u=units[x['case']]
        if x['group']in u or not x['verified']or x['matched']!=x['probes']or x['status']not in ('death','stalled','limit','victory'):raise ValueError('unverified data')
        if x['win']!=(x['status']=='victory'):raise ValueError('outcome')
        u[x['group']]=x
    observations=[]
    for key,z in sorted(units.items()):
        if len({(v['scenario'],v['seed'])for v in z.values()})!=1:raise ValueError('not paired')
        left=[int(z[k]['win'])for k in ('source','nnf1','nnf2')]
        right=[int(z[k]['win'])for k in ('off_source','nnnon1')]
        observations.append((left,right))
    return summarize(observations)
def tests():
    for cases in [
        [([1,0],[1,0]),([1,1],[0,1])],
        [([1,1,0],[0,0]),([1,0,1],[1,0]),([0,0,1],[0,1])],
        [([0,0],[0,0]),([0,0],[1,1])],
        [([0,1],[1,1]),([1,1,1],[1,0]),([0,0,1],[1,0,0])]]:
        reference=Counter(sum(q)for q in product(*[[a-b for a in l for b in r]for l,r in cases]))
        m,n=PMF(cases)
        assert reference==m and sum(reference.values())==n
        d=summarize(cases);assert abs(d['negative']+d['positive']+d['tied']-1)<1e-12
    print('PASS rematching by explicit enumeration')
if __name__=='__main__':
    tests()
    if len(sys.argv)>1:
        root=Path(sys.argv[1]);r=derive(json.loads((root/'rows.json').read_bytes()))
        r=json.loads(json.dumps(r,allow_nan=False))
        out=root/'rematching.json'
        if not out.exists():out.write_text(json.dumps(r,indent=2),encoding='utf8')
        if json.loads(out.read_bytes())!=r:raise ValueError('report')
        print('PASS repeat panel',r['independent_units'],r['combinations'])

