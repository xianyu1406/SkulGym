"""Conservative action and observation evidence for field services.
Only observed state, valid user-level commands and recorded effects are used.
"""
from __future__ import annotations
import collections,struct,gzip,json,re,hashlib,sys
from pathlib import Path
from bisect import bisect_left,bisect_right
TYPE=('MagicalSlime','CleansingObject','Arachne','HealthAuxiliaryEquipment','PurchasableCurrency')
def require(b,why):
    if not b:raise ValueError(why)
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(f):return json.loads(f.read_bytes())
def item(offer):return (offer or '').split('|')[0]
def spots(s,key):
    return [j for j,x in enumerate(s['slots'])if item(x)==key]
def obj(s,name):
    for j,u in enumerate(s['objectNames']):
        if u.split('/',1)[0]==name:
            y=s['objectIds'][j]
            yield dict(pos=j,id=y,usable=s['objects'][6*j+2]!=0,active=s['objects'][6*j+3]!=0,focus=s['interacting']==y)
def window(before,states,amount=180):
    for z in states:
        if z['room']!=before['room']or z['map']!=before['map']or z['frame']-before['frame']>amount:break
        yield z
def attribute_upgrade(s,after,cost,next_attempt):
    # Close the current attribution window at the next requested upgrade.
    # Several visits to the same NPC may precede a single debit.
    paid=changed=None
    for z in window(s,after,540):
        if z['frame']>=next_attempt:break
        if cost<=0 or s['bones']-z['bones']!=cost:continue
        if paid is None:paid=z['frame']
        if sorted([z['skull'],z['nextSkull']])!=sorted([s['skull'],s['nextSkull']]):
            changed=z['frame'];break
    return paid,changed
def validate_shelf(before,target,states,actions,choices):
    focus=list(obj(before,'MagicalSlime'))
    start=before['frame'];expected=next((v['extra']for v in target['bids']if v['kind']=='MagicalSlime'and v['action']=='service duplicate'),'')
    rule=re.search(r'expected (\S+) at ([0-8])(?:\s|$)',expected)
    sample=dict(source_tick=start,issued=bool(actions[start]&2048),active=any(v['active']and v['focus']and v['usable']for v in focus),prediction=bool(rule),okay=False)
    if not rule:return sample
    key,k=rule.group(1),int(rule.group(2))
    initial=spots(before,key)
    sample.update(item=key,slot=k,prior=initial)
    if not initial or k not in initial:return sample
    earlier=[r for r in choices if r['room']==before['room']and 0<start-r['frame']<=1600]
    transport=[r for r in earlier if r['chosen'].startswith('act confirmed slot exchange ')]
    history=[(v['frame'],spots(v,key))for v in earlier]
    sample['previous']=[dict(at=i,slots=z)for i,z in history if z and k not in z]
    sample['moved']=bool(transport and sample['previous']and
         any(q['chosen']=='act confirmed slot exchange '+str(k)and k in spots(q,key)for q in transport))
    others=set(before['objectIds']);drops=[]
    for z in window(before,states,1500):
        for j,text in enumerate(z['stock']):
            ident=z['objectIds'][j]
            if ident in others or not(text or'').startswith('Item|')or z['prices'][j]!=0:continue
            others.add(ident)
            drops.append((z['frame'],text.split('|')[1],ident))
    if not drops:return sample
    first,selected,ident=drops[0];other=sum(t==first for t,_,_ in drops)
    intervening=[v for v in choices if start<v['frame']<first and v['chosen'].startswith('act ')and
                 not v['chosen'].startswith('act candidate drop ')]
    act=next((t for t in choices if first<=t['frame']<=start+1500 and t['room']==before['room']and t['chosen']=='act Item '+key),None)
    sample.update(match=selected==key,new_at=first,simultaneous=other,intervening=len(intervening))
    if act is None:return sample
    tick=act['frame']
    proof=next((v for v in window(before,states,1500)if v['frame']==tick),None)
    acquired=next((v for v in window(before,states,1500)if v['frame']>tick and len(spots(v,key))>len(initial)),None)
    focused=bool(proof and ident==proof['interacting']and len(spots(proof,key))==len(initial))
    sample.update(acquire_at=tick,held=bool(actions[tick]&2048),targeted=focused,
        first_growth=acquired['frame']if acquired else None,after=spots(acquired,key)if acquired else [])
    sample['okay']=bool(sample['active']and sample['issued']and sample['match']and other==1 and not intervening and
       sample['held']and focused and acquired and k in sample['after'])
    return sample
def scan(folder):
    decision=folder/'decisions.jsonl';control=folder/'actions.bin';obs=folder/'states.jsonl.gz'
    bar=read(folder/'episode.json')['end']['frame']
    keys=[v for v, in struct.iter_unpack('<I',control.read_bytes())]
    choices=list(map(json.loads,decision.read_text('utf-8-sig').splitlines()))
    require(len(keys)==bar and all(read(folder/'protection.json').values()),'unconfirmed input')
    marks=[x for x in choices if x['chosen']in ('act service cleanse','act field use cleanse','act service duplicate')
                              or x['chosen'].startswith('act awaken ')]
    cuts=sorted(m['frame']for m in marks)
    cache=[];rooms=collections.defaultdict(set);stats=collections.Counter();last=-1
    with gzip.open(obs,'rb')as f:
        for line in f:
            z=json.loads(line);t=z['frame']
            require(last<t<bar,'time');last=t
            for u in z['objectNames']:
                cls=u.split('/',1)[0]
                if cls in TYPE:rooms[cls].add(z['room']);stats[cls]+=1
            j=bisect_right(cuts,t)
            if j and t-cuts[j-1]<=1500:cache.append(z)
    times=[z['frame'] for z in cache]
    receipts=[];missing=[]
    for row in marks:
        t=row['frame'];i=bisect_left(times,t)
        if i==len(cache)or times[i]!=t:missing.append([t,row['chosen']]);continue
        s=cache[i];after=cache[i+1:];kind=row['chosen']
        if kind=='act service duplicate':
            a=validate_shelf(s,row,after,keys,choices);a['service']='copy'
        elif kind.startswith('act awaken '):
            bid=next((v for v in row['bids']if v['kind']=='Arachne'and v['action']==kind[4:]),None)
            cost=bid['price']if bid else 0
            next_attempt=min([v['frame'] for v in marks if v['frame']>t and v['chosen'].startswith('act awaken ')]or[bar])
            paid,changed=attribute_upgrade(s,after,cost,next_attempt)
            a=dict(service='awaken',at=t,cost=cost,debited=paid,next_attempt=next_attempt,issued=bool(keys[t]&2048),
               changed=changed,focus=any(x['active']and x['focus']and x['usable']for x in obj(s,'Arachne')))
            a['okay']=bool(a['issued']and a['focus']and a['changed'])
        else:
            group=[q for q in obj(s,'CleansingObject')if q['focus']and q['active']and q['usable']]
            used=next((z['frame'] for z in window(s,after)for q in obj(z,'CleansingObject')if len(group)==1 and
                q['id']==group[0]['id']and not q['active']),None)
            a=dict(service='cleanse',at=t,issued=bool(keys[t]&2048),focused=len(group)==1,disabled=used)
            a['okay']=bool(a['issued']and a['focused']and used)
        a.update(room=s['room'],enemies=s['enemyCount'],cleared=s['cleared'])
        receipts.append(a)
    for key in ('debited','changed'):
        marks=[r[key]for r in receipts if r['service']=='awaken' and r[key]is not None]
        require(len(marks)==len(set(marks)),'one observation per paid upgrade')
    return dict(keys=sha(control),states=sha(obs),decisions=sha(decision),receipts=receipts,missing=missing,
        opportunities={k:dict(observations=stats[k],room_codes=sorted(rooms[k]))for k in TYPE})
def table(doc):
    actions=[x for t in doc['runs']for x in t['receipts']]
    return {k:dict(observed=sum(v['service']==k for v in actions),supported=sum(v['service']==k and v['okay']for v in actions),
             with_enemy_uncleared=sum(v['service']==k and v['okay']and v['enemies']>0 and not v['cleared']for v in actions))
            for k in ('cleanse','awaken','copy')}
def compile_data(roots):
    result=dict(schema='field-service/v1',runs=[scan(r)for r in roots],code=sha(Path(__file__)),
        scope='Sparse observed transitions. One room can have more than one identifier. Object activation is not proof of a buff or curse value. Copy matching needs interaction, a unique fresh item and confirmed inventory growth; it cannot prove every future selection or utility.')
    require(len(set(g['keys']for g in result['runs']))==len(roots),'duplicate')
    result['summary']=table(result)
    return result
if __name__=='__main__':
    q=compile_data([Path(t)for t in sys.argv[2:]])
    with Path(sys.argv[1]).open('x',encoding='utf8')as f:json.dump(q,f,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=1)
    print(q['summary'])
