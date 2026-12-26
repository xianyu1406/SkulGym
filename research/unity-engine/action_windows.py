"""Timing labels and action availability have separate denominators.
The forecast observes only the prefix. These labels can never trigger game inputs.
"""
from contact_intervals import series
from collections import Counter
from pathlib import Path
import math,sys,json
def require(x,k):
    if not x:raise ValueError(k)
def opportunity(parts,state):
    counter=Counter();ledger=[]
    for start,forecasts,at,amount,limit in series(parts):
        center=forecasts.get('stable_mean')
        if center is None:continue
        counter['issued']+=1
        observed=at is not None or limit>=center+2
        left=max(start,center-9)
        right=min(center-4,limit,at-1 if at is not None else center)
        require(0<=left and start+4<=center<=start+90,'lead time')
        # No lookahead beyond the next contact on this source: it supersedes
        # the old forecast. An early contact can close the window entirely.
        flags=[];press=0;dashed=False;swap=False;other=False;protected=False;shield=False
        for t in range(left,right+1):
            r=state(t)
            if not r['complete']:continue
            p=r['flags'];k=r['key']
            if not r['live'] or p&(64|128|2048)or not p&4096:continue
            if k&(32|512):press+=1
            if k&32:dashed=True
            if k&512:swap=True
            if k&(64|128|256|1024):other=True
            if p&(4|8):protected=True
            if r['shield']>0:shield=True
            if (p&3)==3 and not p&(4|8):flags.append(t)
        hit=bool(at is not None and abs(at-center)<=2)
        paid=bool(hit and amount>0)
        available=bool(flags);unspent=available and not(dashed or swap)
        ledger.append(dict(issued=start,center=center,next_tick=at,available=len(flags),first=flags[0]if flags else None,
            known=observed,hit=hit,positive=paid,debited=amount if paid else 0.,dash=dashed,swap=swap,attack=other,
            protected=protected,shield=shield,actions=press,superseded=bool(right<left and at is not None)))
        if not observed:counter['censored']+=1;continue
        for k,v in [('known',True),('hit',hit),('positive',paid),('available',available),('superseded',right<left),
            ('already_dash',dashed),('already_swap',swap),('active_protection',protected),('some_shield',shield),
            ('available_and_paid',available and paid),('unspent',unspent),('unspent_with_attack',unspent and other),
            ('unspent_paid',unspent and paid),('unspent_paid_no_shield',unspent and paid and not shield),
            ('unspent_no_cost',unspent and not paid)]:counter[k]+=int(v)
        if unspent and paid:counter['unspent_amount']+=amount
    check=counts(ledger)
    require(all(math.isclose(counter[k],check.get(k,0),rel_tol=1e-8)for k in counter),'independent tally')
    return dict(ledger=ledger,counts=check)
def counts(records):
    c=Counter()
    for r in records:
        t=r['issued'];aim=r['center'];f=r['next_tick'];first=r['first']
        require(4<=aim-t<=90 and (f is None or f>t)and
           r['hit']==bool(f is not None and abs(f-aim)<=2)and r['positive']==bool(r['hit']and r['debited']>0),'labels')
        require(r['available']>=0 and (r['available']>0)==(first is not None)and 0<=r['actions']<=6 and
           ((r['dash']or r['swap'])==(r['actions']>0)),'opportunity')
        if first is not None:
            require(max(t,aim-9)<=first<=aim-4 and (f is None or first<f)and r['available']<=6,'time window')
        c['issued']+=1
        if not r['known']:
            require(f is None and not r['hit'],'censoring')
            c['censored']+=1;continue
        c['known']+=1
        for k,v in [('hit','hit'),('positive','positive'),('already_dash','dash'),('already_swap','swap'),
                    ('active_protection','protected'),('some_shield','shield'),('superseded','superseded')]:
            if r[v]:c[k]+=1
        if r['available']:
            c['available']+=1
            if r['positive']:c['available_and_paid']+=1
            if r['actions']==0:
                c['unspent']+=1
                if r['attack']:c['unspent_with_attack']+=1
                if r['positive']:
                    c['unspent_paid']+=1;c['unspent_amount']+=r['debited']
                    if not r['shield']:c['unspent_paid_no_shield']+=1
                else:c['unspent_no_cost']+=1
    return {k:round(v,5)for k,v in c.items()}
def evaluate(doc):
    require(doc['schema']=='timing-action-opportunity/v1','format')
    c=Counter();ids=set()
    for r in doc['samples']:
        require(r['id']not in ids and counts(r['results']['ledger'])==r['results']['counts'],'proof')
        ids.add(r['id']);c.update(r['results']['counts'])
    return {k:round(v,5)for k,v in c.items()}
if __name__=='__main__':print(evaluate(json.loads(Path(sys.argv[1]).read_bytes())))
