"""Turn sparse logs of an unmodified actor into a portable opportunity audit.
The consumer can recompute the funnel; raw saves, labels and game assets stay private.
"""
from __future__ import annotations
import bisect,gzip,json,sys,hashlib,struct
from pathlib import Path
from itertools import groupby
from store_funnel import SCHEMA,check,merge,evaluate
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def market(s):return (s.get('map')or'').startswith('BlackMarket')
def blocks(p):
    last=-1;group=[]
    with gzip.open(p,'rb')as f:
        for line in f:
            if b'BlackMarket' in line:
                v=json.loads(line)
                if market(v):
                    check(v['frame']>last,'time order');last=v['frame'];group.append(v);continue
            if group:yield group;group=[]
    if group:yield group
def items(z):return sorted(t for t in z['stock']if t and t.startswith('Item|'))
def effect(before,after,pick):
    name=pick['action'];kind=name.split(' ',1)[0]
    wanted=name.split(' ',1)[-1]
    if kind=='Item':return wanted in after['items']and wanted not in before['items']
    if kind=='Quintessence':return before.get('essence')!=wanted==after.get('essence')
    if kind=='Weapon':return wanted in (after['skull'],after['nextSkull']) and wanted not in (before['skull'],before['nextSkull'])
    if kind=='refresh':
        x=items(before);y=items(after)
        return len(x)==len(y)>0 and x!=y
    if name.startswith('resource Bone '):
        return after['bones']>=before['bones']+int(name.split()[-1])
    return False
def extract(d,states,btn,until):
    frame=d['frame'];target=d['chosen'][4:];kind=target.split(' ',1)[0]
    if target.startswith('resource Bone '):kind='bone'
    selected=[b for b in d['bids']if b.get('action')==target]
    q=[b for b in d['bids']if b['kind']=='CollectorReroll']
    check(len(q)<=1,'multiple market refreshes need instance ids')
    quote=dict(cost=q[0]['price'],value=q[0]['value'],net=q[0]['marginal'],scored=q[0]['reason']=='value of new shelf')if q else None
    pre=next((s for s in states if s['frame']==frame and s['room']==d['room']),None)
    consistent=pre is not None and pre['gold']==d['gold']and pre['items']==d['items']
    mask=struct.unpack_from('<I',btn,frame*4)[0]
    z=dict(tick=frame,room=d['room'],kind=kind,quote=quote,cash=d['gold'],reserve=d['foodReserve'],
        matched=len(selected),pressed=bool(mask&2048),aligned=consistent,
        currency=None,cost=0,value=None,debit_after=None,effect_after=None,window=max(1,until-frame))
    if len(selected)!=1:return z
    p=selected[0];cost=p['price']
    z.update(cost=cost,currency=p['currency'],value=p['value'])
    unlabelled=p['kind']=='CollectorReroll' and kind=='refresh' and not z['currency']
    if consistent and cost>0 and (z['currency']=='Gold' or unlabelled):
        for s in states:
            f=s['frame']
            if f<=frame:continue
            if f>=until or s['room']!=d['room']:break
            if d['gold']-s['gold']!=cost:continue
            if z['debit_after'] is None:z['debit_after']=f-frame
            if effect(pre,s,p):z['effect_after']=f-frame;break
    return z
def accounting(p):
    files=dict(actions=p/'actions.bin',sample=p/'states.jsonl.gz',end=p/'episode.json',
        decisions=p/'decisions.jsonl',guard=p/'protection.json')
    d=[json.loads(line)for line in files['decisions'].read_text('utf-8-sig').splitlines()]
    btn=files['actions'].read_bytes()
    check(len(btn)==4*json.loads(files['end'].read_bytes())['end']['frame']and all(json.loads(files['guard'].read_bytes()).values()),'guard')
    chosen=[w for w in d if market(w)and w['chosen'].startswith('act ')]
    charged=lambda m:any(t.get('action')==m['chosen'][4:]and t['price']>0 for t in m['bids'])
    payment=sorted(m['frame']for m in chosen if charged(m))
    visited=[];found=[]
    for chunk in blocks(files['sample']):
        start=chunk[0]['frame'];end=chunk[-1]['frame']+1
        inside=[z for z in chosen if start<=z['frame']<end]
        found.extend(z['frame']for z in inside)
        opts=[t for a in d if market(a) and start<=a['frame']<end for t in a['bids']]
        actions=[]
        for a in inside:
            i=bisect.bisect_right(payment,a['frame'])
            stop=min(end,payment[i])if i<len(payment)else end
            actions.append(extract(a,chunk,btn,stop))
        visited.append(dict(samples=len(chunk),min_tick=start,ticks=end-start,room_ids=sorted({m['room']for m in chunk}),
           actions=actions,bone_samples=sum(any(z and z.startswith('Wallet|Bone|')for z in s['stock'])for s in chunk),
           currency_samples=sum(any(z.startswith('PurchasableCurrency/')for z in s['objectNames'])for s in chunk),
           wallet_quotes=sum(t['kind']=='PurchasableCurrency'for t in opts),
           bone_quotes=sum((t.get('offer')or'').startswith('Wallet|Bone|')for t in opts)))
    missing=[m['frame']for m in chosen if m['frame']not in found]
    check(len(found)+len(missing)==len(chosen),'duplicate assignment')
    return dict(source={k:digest(v)for k,v in files.items()},blocks=visited,unlocated=missing,summary=merge(visited))
def make(dirs,design):
    out=dict(schema=SCHEMA,protocol=digest(design),code=digest(Path(__file__)),attempts=[accounting(p)for p in dirs],
        scope='Events under the same logged actor. No state interpolation or access to future offers. A visible interaction does not imply payment. A debit alone is not a receipt for delivery. Sparse sampling can miss effects. One continuous market visit can span two room identifiers. Self-reported expected utility is not a measured gain.')
    evaluate(out)
    return out
if __name__=='__main__':
    doc=make([Path(f)for f in sys.argv[3:]],Path(sys.argv[2]))
    with Path(sys.argv[1]).open('x',encoding='utf8')as stream:json.dump(doc,stream,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=1)
    for a in doc['attempts']:print(a['unlocated'],a['summary']['totals'])
