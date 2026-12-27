"""Relate actor observations to the first *observed* phase divergence."""
from collections import Counter,defaultdict
import math

def ensure(q,why):
    if not q:raise ValueError(why)
def organize(rows,n,counts):
    active={};phases=defaultdict(list);by=defaultdict(dict);locations={};stats=Counter();previous=-1
    for r in rows:
        t,seq,depth,kind,after,id_,owner,tag,state,op,x,y,clock,span=r
        ensure(previous<=t<n and t>=0 and kind in (1,2,3) and after in (0,1) and 0<=depth<96 and
               0<=seq<counts[t]and all(math.isfinite(v)for v in (x,y,clock,span)),'fields')
        previous=t;k=(t,seq)
        if not after:
            ensure(k not in locations,'duplicate')
            locations[k]=kind;active[k]=depth
        else:ensure(locations[k]==kind and active.pop(k)==depth,'paired invocation')
        match=None
        if id_:
            labels=by[owner];match=(owner,labels.setdefault(id_,len(labels)))
        else:stats['missing']+=1
        stats['before'if not after else'after']+=1
        phases[t].append(((kind,after,depth,match,tag),state,op,x,y,clock,span))
    ensure(not active and stats['before']==stats['after'],'unfinished')
    return dict(rows=phases,locations=locations,summary=dict(stats,owners=sum(len(q)for q in by.values())))
def compare(a,b,limit):
    left,right=a['rows'],b['rows'];fields=('order','collection','slot_state','position','position_large','time','time_large','duration')
    first={k:None for k in fields};earliest={};unmatched=absent=aligned=0
    def hit(name,t,data):
        if first[name]is None:first[name]=t;earliest[name]=data
    def item(q):return dict(role=q[0],after=q[1],depth=q[2],owner=list(q[3])if q[3]else None,tag=q[4])
    for t in sorted(set(left)|set(right)):
        if t>=limit:break
        x=left.get(t,[]);y=right.get(t,[])
        p=[v[0]for v in x];q=[v[0]for v in y]
        if p!=q:
            unmatched+=1;j=next((i for i,(v,w)in enumerate(zip(p,q))if v!=w),min(len(p),len(q)))
            record=dict(index=j,left=item(p[j])if j<len(p)else None,right=item(q[j])if j<len(q)else None)
            hit('order',t,record)
            if Counter(p)!=Counter(q):hit('collection',t,record)
            continue
        for j,(u,v)in enumerate(zip(x,y)):
            if u[0][3]is None:absent+=1;continue
            aligned+=1
            length=math.hypot(v[3]-u[3],v[4]-u[4]);time=abs(v[5]-u[5]);period=abs(v[6]-u[6])
            code=u[1:3]!=v[1:3]
            if not(code or length or time or period):continue
            witness=dict(index=j,task=item(u[0]),a=list(u[1:]),b=list(v[1:]),distance=length,timer=time)
            if code:hit('slot_state',t,witness)
            if length:hit('position',t,witness)
            if length>.001:hit('position_large',t,witness)
            if time:hit('time',t,witness)
            if time>.0001:hit('time_large',t,witness)
            if period:hit('duration',t,witness)
    return dict(first=first,witness=earliest,unmatched_ticks=unmatched,missing_rows=absent,matched_rows=aligned,limit=limit)
