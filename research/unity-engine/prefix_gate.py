"""Independent, private prefix gate for engineering trials. No clone claim.

Require equality on every observed tick, not only a terminal digest. Exact array
order is deliberate. A time counter drift is reported; a stream of button or
geometry changes is never excused as ordinary stochasticity for branch release.
"""
from __future__ import annotations
import math,json,gzip,hashlib,struct,itertools
from collections import Counter
from pathlib import Path
from engine_run import sha,read,save,must

ID_SEQS=('enemyIds','projectileIds','objectIds','wardIds','mechanismIds','breakableIds')
ID_REFS=('playerId','moveId','barrierId','interacting')
EXCLUDED={'playSeconds','inputWait'}
class IDMap:
    def __init__(self):
        self.a={};self.b={};self.changed=0
    def observe(self,j,k):
        if int(j)!=j or int(k)!=k:return False
        j=int(j);k=int(k)
        if j==0 or k==0:return j==k
        if j in self.a or k in self.b:return self.a.get(j)==k and self.b.get(k)==j
        self.a[j]=k;self.b[k]=j
        if j!=k:self.changed+=1
        return True
    def linked(self,j,k):
        if j==k==0:return True
        return (j in self.a and self.a[j]==k and self.b.get(k)==j)or(j==k and j not in self.a and k not in self.b)
def records(name,first,final):
    with gzip.open(name,'rb')as raw:
        for i,buf in enumerate(raw):
            x=json.loads(buf);must(i==x['frame'],'lost prefix row')
            yield x
    yield final
def check_pair(left,right,mapper,start0,start1):
    if left.keys()!=right.keys()or len(left)!=368:raise ValueError('schema changed')
    raw={k for k in left if left[k]!=right[k]}
    drift=raw.copy()
    for name in ID_SEQS:
        x=left[name];y=right[name]
        if len(x)!=len(y)or any(not mapper.observe(a,b)for a,b in zip(x,y,strict=True)):
            drift.add(name)
        else:drift.discard(name)
    for name in ID_REFS:
        if not mapper.observe(left[name],right[name]):drift.add(name)
        else:drift.discard(name)
    # IDs nested in contacts must already be registered as bodies or be identical.
    if 'hits'in drift:
        ok=len(left['hits'])==len(right['hits'])
        for x,y in zip(left['hits'],right['hits']):
            xa=x.split('|');ya=y.split('|')
            if len(xa)<2 or len(xa)!=len(ya)or xa[0]!=ya[0]or xa[2:]!=ya[2:]:ok=False;break
            try:ok=ok and mapper.linked(int(xa[1]),int(ya[1]))
            except ValueError:ok=False
        if ok:drift.discard('hits')
    if 'sweeps'in drift:
        x=left['sweeps'];y=right['sweeps']
        if len(x)==len(y) and len(x)%5==0 and all(mapper.linked(a,b)if i%5==4 else a==b for i,(a,b)in enumerate(zip(x,y))):drift.discard('sweeps')
    for name in ('unityFrame','bindFrame'):
        if left[name]-start0==right[name]-start1:drift.discard(name)
        else:drift.add(name)
    return raw,drift-EXCLUDED
def signals(folder,i,cut):
    p=folder/('meter-%03d'%i);fmt=p.with_suffix('.layout').read_text(encoding='utf-8-sig').splitlines()
    must(fmt[3]=='Null'and fmt[4]=='witness'and fmt[10:12]==['True','True'],'missing clock components')
    fields=fmt[0].split();ix={k:j for j,k in enumerate(fields)}
    layout=struct.Struct('<%dd'%len(ix));buf=p.with_suffix('.f64').read_bytes()[:cut*layout.size]
    must(len(buf)==layout.size*cut,'prefix length')
    feed=hashlib.sha256()
    keep='tick room mask held sampled pressed released roomNext delta fixedDt speed px py vx vy hp hpmax floor damage taken kills bosses gold bone seed randomA randomB randomC randomD'.split()
    cols=[ix[k]for k in keep]
    encoder=struct.Struct('<%dd'%(len(cols)+2))
    for t,row in enumerate(layout.iter_unpack(buf)):
        def at(k):return row[ix[k]]
        must(at('tick')==t and at('bind')==at('unity') and at('held')==at('mask') and at('sampled')==262143,'invalid readback')
        must(at('unityNext')==1+at('unity')and at('readerr')==0,'skipped tick')
        must(all(math.isfinite(row[j])for j in cols),'numeric witness')
        feed.update(encoder.pack(*(row[j]for j in cols),at('fixedNext')-at('fixed'),at('bind')-at('unity')))
    v=p.with_suffix('.fence').read_text().splitlines()
    must(int(v[0])==cut and len(v[3].split(','))==4,'missing handoff')
    feed.update(v[3].encode('ascii'))
    return feed.hexdigest()
def compare(folder,a,b,cut,reference=None):
    base=Path(reference)if reference is not None else folder
    x=base/('meter-%03d.jsonl.gz'%a);y=folder/('meter-%03d.jsonl.gz'%b)
    u=read(base/('e%03d'%a)/'fence.json');v=read(folder/('e%03d'%b)/'fence.json')
    p=signals(base,a,cut);q=signals(folder,b,cut)
    mapper=IDMap();count=0;post={};every=Counter();exceptions=Counter();first_raw=None;first_mapped=None
    for t,(m,n)in enumerate(itertools.zip_longest(records(x,None,u),records(y,None,v))):
        must(m!=None and n!=None and m['frame']==n['frame']==t,'unaligned witness')
        if not t:base0=m['unityFrame'];base1=n['unityFrame']
        raw,drift=check_pair(m,n,mapper,base0,base1)
        if raw and first_raw is None:first_raw=t
        if drift and first_mapped is None:first_mapped=t
        if drift and not post:post=dict(tick=t,fields=sorted(drift))
        count+=1;every.update(raw);exceptions.update(drift)
    must(count==cut+1,'wrong prefix cardinality')
    return dict(compared=count,command_frames=cut,first_raw=first_raw,first_mapped=first_mapped,raw_difference=dict(every),
                semantic_difference=dict(exceptions),first_event=post,ids=len(mapper.a),mapped=mapper.changed,
                exact_raw=not any(every.values()),signals_equal=p==q,reference=p,candidate=q,excluded=sorted(EXCLUDED),
                eligible=p==q and not exceptions,caution='Projection only. No claim of hidden state identity, immunity to future divergence, identical object addresses, game timer or true process snapshot.')
