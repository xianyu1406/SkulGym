"""Portable same-goal progress under coarse clocks. Standard library only.
Never award a future arrival to an incomplete, stopped or failed observation.
"""
from dataclasses import dataclass
from statistics import median,geometric_mean
from collections import Counter,defaultdict
from math import isfinite

def positive(x,zero=False):
    if type(x)not in (float,int)or not isfinite(x)or x<0 or (not zero and not x):
        raise ValueError('invalid duration or cost')
    return x

@dataclass(frozen=True)
class Span:
    left:float
    right:float
    def __post_init__(self):
        if positive(self.left,True)>positive(self.right):raise ValueError('reversed time')
    def as_pair(self):return [self.left,self.right]

def enclose(clock,events,stages):
    """Clock pairs are (completed steps, seconds). Events use a rank in 1..stages,
    or zero for the starting state. Each event falls between two clock samples.
    Entries are (completed step count, rank, is_at_an_exact_clock_boundary).
    """
    import bisect
    if type(stages)is not int or not 1<=stages<=10000:raise ValueError('stage count')
    ts=[0];sec=[0.]
    for i,t in clock:
        if type(i)is not int or i<=ts[-1]or positive(t)<=sec[-1]:raise ValueError('clock order')
        ts.append(i);sec.append(t)
    if len(ts)==1:raise ValueError('no elapsed measurements')
    out={};prev=-1;rank=0;lower=0.
    for at,state,exact in events:
        if type(at)is not int or not 0<=at<=ts[-1]or prev>at:raise ValueError('event order')
        if type(state)is not int or not rank<=state<=stages or type(exact)is not bool:raise ValueError('progress rank')
        i=bisect.bisect_right(ts,at)-1
        if exact and ts[i]!=at:raise ValueError('unobserved boundary')
        if state>rank:
            if not exact and i==len(ts)-1:raise ValueError('unbounded right edge')
            out[state]=Span(lower,sec[i if exact else i+1])
        prev=at;rank=state;lower=sec[i]
    return [out.get(i)for i in range(1,stages+1)]

def summarize(rows,budget):
    """One row per assigned attempt. Stop and failure remain in the denominator.
    This contract requires a completed observation period for a known negative.
    For a stopped attempt before the time budget we report a range, never imputation.
    """
    positive(budget);keys=set();bins=Counter();times=defaultdict(list);all_by_deadline=0;possible=0;ended=0
    stages=None;cost=0.;confirmed=0;retired=0
    for r in rows:
        tag=(r['case'],r['repeat'])
        if type(tag[0])is not str or not tag[0]or type(tag[1])is not int or tag[1]<0 or tag in keys:raise ValueError('assignment')
        keys.add(tag)
        status=r['status'];bound=positive(r['wall'],True);cost+=bound
        if status not in ('clear','failure','limit','halt','technical','unstarted'):raise ValueError('closure')
        if (status=='unstarted')!=(bound==0):raise ValueError('unstarted')
        covered=positive(r.get('observed_through',0. if status in ('technical','unstarted')else bound),True)
        if covered>bound or (status in ('clear','failure')and covered!=bound):raise ValueError('coverage')
        if stages is None:stages=len(r['via'])
        if len(r['via'])!=stages or not stages:raise ValueError('unequal targets')
        bins[status]+=1;previous=0.
        for i,arrival in enumerate(r['via']):
            if arrival is None:continue
            z=Span(*arrival)
            if z.left<previous or z.right>covered:raise ValueError('invalid milestone')
            previous=z.left
            times[i].append(z)
        if r['via'][-1]is not None:
            if status!='clear':raise ValueError('terminal not supported')
            z=Span(*r['via'][-1])
            all_by_deadline+=z.right<=budget;possible+=z.left<=budget
            confirmed+=1
        else:
            if status=='clear':raise ValueError('ending missing')
            if status in ('limit','halt','technical','unstarted'):
                retired+=1
                if covered<budget:possible+=1
        ended+=status in ('clear','failure')
    n=len(keys)
    if not n:raise ValueError('empty group')
    results=[]
    for j in range(stages):
        a=times[j]
        results.append(dict(seen=len(a),all_median=[median(v.left for v in a),median(v.right for v in a)]if len(a)==n else None))
    return dict(assigned=n,closed=ended,cleared=confirmed,unresolved=retired,observed_wall=cost,counts=dict(bins),
                budget=budget,by_deadline=[all_by_deadline,possible],targets=results)

def matched(first,second,budget):
    """Matched case, replicate and target only. Equal weight across independent starts.
    The intervals here reflect observation resolution and missingness, not confidence.
    """
    first=list(first);second=list(second)
    a=summarize(first,budget);b=summarize(second,budget)
    def index(items):return {(r['case'],r['repeat']):r for r in items}
    x=index(first);y=index(second)
    if set(x)!=set(y)or len(a['targets'])!=len(b['targets']):raise ValueError('unmatched cases or targets')
    effects=[]
    for i in range(len(a['targets'])):
        ratios=defaultdict(list);both=0
        for k,r in x.items():
            f=r['via'][i];g=y[k]['via'][i]
            if f is None or g is None:continue
            both+=1
            if min(f[0],g[0])>0:ratios[k[0]].append((f[0]/g[1],f[1]/g[0]))
        bounds=None
        if sum(len(j)for j in ratios.values())==len(x):
            bounds=[geometric_mean(geometric_mean(p[j]for p in series)for series in ratios.values())for j in (0,1)]
        effects.append(dict(both=both,base_over_variant=bounds))
    return dict(base=a,variant=b,case_count=len({c for c,j in x}),paired=effects)
