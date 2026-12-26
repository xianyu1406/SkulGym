"""Retrospective lead time and competing observations for zero-valued contacts.

Coverage is opportunity, not prevented damage. The final result of a hit callback
is not interpreted as an evasion, shield or other cause. No future information
is given to the active player.
"""
from __future__ import annotations
import json,sys,math,hashlib,gzip
from collections import defaultdict,Counter
from pathlib import Path

WINDOWS=(45,90,180)
LEAD=4
def check(ok,text):
    if not ok:raise ValueError(text)
def distance(a,b):return math.dist((a[2],a[3]),(b[2],b[3]))
def audit(events,limit,h):
    check(h in WINDOWS and type(limit)is int and limit>=0,'horizon')
    groups=defaultdict(list);used=set()
    for e in events:
        tick,ident,x,y,amount=e
        check(type(tick)is int and 0<=tick<=limit and type(ident)is int and ident>=0 and
              math.isfinite(x)and math.isfinite(y)and math.isfinite(amount)and amount>=0,'record')
        check((tick,ident)not in used,'multi-contact should be combined')
        used.add((tick,ident));groups[ident].append(e)
    out=Counter()
    for line in groups.values():
        check(all(a[0]<b[0]for a,b in zip(line,line[1:])),'order')
        first=line[0];label='paid'if first[4]>0 else'zero'
        future=[t for t in line[1:]if LEAD<=t[0]-first[0]<=h and t[4]>0]
        out[label+'_anchors']+=1
        out[label+'_event' if future else label+('_none'if first[0]+h<=limit else'_censored')]+=1
        if any(distance(first,t)<=1.5 for t in future):out[label+'_local']+=1
        for j,t in enumerate(line):
            if t[4]<=0:continue
            out['paid']+=1;out['damage']+=t[4]
            before=[u for u in line[:j]if LEAD<=t[0]-u[0]<=h]
            for prefix,near in (('source',before),('local',[v for v in before if distance(v,t)<=1.5])):
                zero=any(u[4]==0 for u in near);paid=any(u[4]>0 for u in near)
                name=prefix+'_'+('both'if zero and paid else'zero'if zero else'paid'if paid else'none')
                out[name]+=1;out[name+'_damage']+=t[4]
    return out
def cleaned(x):
    d={}
    for k in ('zero','paid'):
        check(x[k+'_anchors']==sum(x[k+suffix] for suffix in ('_event','_none','_censored')),'outcome')
        d[k]=dict(total=x[k+'_anchors'],event=x[k+'_event'],local=x[k+'_local'],
            none=x[k+'_none'],censored=x[k+'_censored'],known=x[k+'_event']+x[k+'_none'])
    for prefix in ('source','local'):
        d[prefix]={k:dict(hits=x[prefix+'_'+k],amount=round(x[prefix+'_'+k+'_damage'],4))for k in ('zero','paid','both','none')}
        check(sum(a['hits']for a in d[prefix].values())==x['paid']and
             math.isclose(sum(x[prefix+'_'+k+'_damage']for k in d[prefix]),x['damage'],abs_tol=1e-6),'attribution')
    d.update(events=x['paid'],damage=round(x['damage'],4))
    return d
def summarize(parts):
    return {str(h):cleaned(sum((audit(p['events'],p['limit'],h)for p in parts),Counter()))for h in WINDOWS}
def parse(messages):
    out=defaultdict(float)
    for s in messages or []:
        parts=s.split('|')
        if len(parts)!=7:return None
        try:
            actor=int(parts[1]);quantity=float(parts[5])
        except (TypeError,ValueError):return None
        if not actor or not math.isfinite(quantity)or quantity<0:return None
        out[actor]+=quantity
    return out
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def extract(folder,label):
    f=folder/'states.jsonl.gz';cmd=folder/'actions.bin';ep=folder/'episode.json'
    end=json.loads(ep.read_bytes())['end'];total=end['frame']
    check(cmd.stat().st_size==total*4,'controls')
    prev=None;blocks=[];ids={};stats=Counter()
    with gzip.open(f,'rb')as h:
        for line in h:
            r=json.loads(line);t=r['frame']
            check(0<=t<total and (not prev or prev['frame']<t),'trajectory')
            stats['observations']+=1
            if prev is None:stats['initial_counter']=r['taken']
            boundary=prev is None or r['room']!=prev['room']or r['map']!=prev['map']or t-prev['frame']>60
            if boundary:
                group=dict(limit=t,events=[]);blocks.append(group);ids={}
            group['limit']=t
            amount=0. if not prev else r['taken']-prev['taken']
            stats['positive_increments']+=max(0.,amount)
            stats['negative_increments']+=max(0.,-amount)
            if amount<0:stats['decreases']+=1
            marks=parse(r.get('hits'));prev=r
            if not r.get('hits'):
                if amount>0:stats['missing']+=1;stats['missing_amount']+=amount
                continue
            stats['with_marks']+=1
            if marks is None:reason='unreadable'
            elif boundary or amount<0 or abs(sum(marks.values())-amount)>.05+1e-7:reason='misaligned'
            else:reason='matched'
            stats[reason]+=1;stats[reason+'_amount']+=max(0.,amount)
            if reason!='matched':continue
            for sid,amt in marks.items():
                n=ids.setdefault(sid,len(ids));group['events'].append([t,n,r['footX'],r['footY'],round(amt,4)])
    check(prev is not None,'empty log')
    stats['last_counter']=prev['taken'];stats['end_counter']=end['taken'];stats['tail_amount']=end['taken']-prev['taken']
    check(stats['with_marks']==stats['matched']+stats['misaligned']+stats['unreadable'],'labels')
    check(math.isclose(stats['positive_increments'],sum(stats[k+'_amount']for k in
            ('missing','misaligned','unreadable','matched')),abs_tol=.01),'counter increments')
    blocks=[q for q in blocks if q['events']]
    return dict(label=label,sources=[digest(p)for p in (f,cmd,ep)],controls=total,ledger={k:round(v,4)for k,v in stats.items()},
           parts=blocks,summary=summarize(blocks))
def make(plan,units):
    x=dict(schema='contact-history/v1',code=digest(Path(__file__)),protocol=digest(plan),
       attempts=[extract(folder,role)for role,folder in units],
       scope='Anonymous local event IDs reset at every boundary. Unobserved terminal interval is separate. Eligibility is based on matched contact values and the total damage counter. Multiple exposures from a single episode are not independent trials. These are coverage opportunities, not inferred interventions.')
    verify(x);return x
def verify(x):
    q=x['attempts']
    check(x['schema']=='contact-history/v1'and len(set(r['sources'][1]for r in q))==len(q)>0,'distinct')
    for r in q:
        check(r['summary']==summarize(r['parts']),'recompute')
        v=r['ledger'];get=lambda k:v.get(k,0)
        check(get('with_marks')==sum(get(k)for k in ('matched','unreadable','misaligned'))and
            math.isclose(get('positive_increments'),sum(get(k+'_amount')for k in ('missing','matched','unreadable','misaligned')),abs_tol=.01)and
            math.isclose(get('initial_counter')+get('positive_increments')-get('negative_increments'),get('last_counter'),abs_tol=.01)and
            math.isclose(get('last_counter')+get('tail_amount'),get('end_counter'),abs_tol=.01),'endpoint')
        check(all(0<=p['limit']<r['controls']for p in r['parts']),'coverage')
        check(sum(len({e[0]for e in p['events']})for p in r['parts'])==get('matched'),'contact records')
    return [r['summary']['90']for r in q]
if __name__=='__main__':
    x=json.loads(Path(sys.argv[1]).read_bytes())
    for t,v in zip(x['attempts'],verify(x)):print(t['label'],v['events'],v['zero'],v['local']['zero'])
