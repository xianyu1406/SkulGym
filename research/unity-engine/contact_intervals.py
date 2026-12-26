"""Causal next-contact forecasts from observed timestamps alone. No online control."""
from __future__ import annotations
from collections import defaultdict,Counter
from pathlib import Path
from contact_signal import verify,check
import json,sys

class Clock:
    """One visible source in a continuous sampled segment. Lifetime limited to one segment."""
    __slots__=('last','gap')
    def __init__(self):self.last=None;self.gap=None
    def observe(self,tick):
        check(type(tick)is int and tick>=0 and (self.last is None or tick>self.last),'order')
        first=self.last;prev=self.gap;self.last=tick
        if first is None:return {}
        gap=self.gap=tick-first
        if not 4<=gap<=90:return {}
        out={'last':tick+gap}
        if prev is not None and 4<=prev<=90 and 40*abs(prev-gap)<=max(40,prev+gap):
            out['stable_mean']=tick+(prev+gap+1)//2
            out['stable_last']=tick+gap
        return out

METHODS=('last','stable_last','stable_mean')
TOLERANCES=(0,2,5)
def series(parts):
    for segment in parts:
        clocks={};pending={}
        for event in segment['events']:
            t,key,_,_,amount=event
            if key not in clocks:clocks[key]=Clock()
            if key in pending:
                issued,forecast=pending.pop(key)
                if forecast:yield issued,forecast,t,amount,segment['limit']
            pending[key]=(t,clocks[key].observe(t))
        for issued,forecast in pending.values():
            if forecast:yield issued,forecast,None,None,segment['limit']

def measure(parts):
    numbers={(name,w):Counter()for name in METHODS for w in TOLERANCES}
    total=sum(1 for b in parts for v in b['events']if v[4]>0)
    cost=sum(v[4]for b in parts for v in b['events'])
    for t,future,seen,amount,limit in series(parts):
        for name,pred in future.items():
            check(t+4<=pred<=t+90,'lead time')
            for w in TOLERANCES:
                q=numbers[name,w];q['emitted']+=1;q['sum_lead']+=pred-t
                if seen is None and limit<pred+w:
                    q['censored']+=1;continue
                q['assessed']+=1
                if seen is None or abs(seen-pred)>w:continue
                q['hit']+=1
                if amount>0:q['positive']+=1;q['amount']+=amount
    out={}
    for (name,w),c in numbers.items():
        check(c['assessed']+c['censored']==c['emitted'] and c['positive']<=c['hit']<=c['assessed']
          and c['positive']<=total and c['amount']<=cost+1.e-6,'unique next event')
        out.setdefault(name,{})[str(w)]={k:round(c[k],5) for k in ('emitted','assessed','censored','hit','positive','amount','sum_lead')}
    check(out['stable_last']['2']['emitted']==out['stable_mean']['2']['emitted'],'paired forecasts')
    return dict(positive_contacts=total,observed_amount=round(cost,4),methods=out)
def recompute(docs):
    results={};used=set()
    for label,x in docs:
        verify(x)
        for t in x['attempts']:
            key=label+'/'+t['label']
            check(key not in results and t['sources'][1]not in used,'independent evidence')
            used.add(t['sources'][1]);results[key]=measure(t['parts'])
    return results
if __name__=='__main__':
    for f in sys.argv[1:]:
        x=json.loads(Path(f).read_bytes());verify(x)
        for t in x['attempts']:
            q=measure(t['parts'])
            print(t['label'],q['positive_contacts'],q['methods']['stable_mean']['2'])
