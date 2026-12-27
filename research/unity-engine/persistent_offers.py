"""Account for permanent acquisition independently of item use, sale or salvage.

Identities are local to one continuous room. Never infer a purchase from a
recommendation, an inventory slot or the absence of a later offer.
"""
from pathlib import Path
import gzip
import hashlib
import json
import struct
import sys

KEY='DarkQuartz'
def require(v,why):
    if not v:raise ValueError(why)
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def product(s):
    t=(s or '').split('|')
    return '|'.join(t[:2])if len(t)>1 and t[0]and t[1]else None

def reconcile(samples,decisions,mask,old,warm,cold):
    offers={};changes=[];uncertain=[];fired=[];before=set(old)
    slots={};all_known=set(old);last=-1;skipped=0;attempts=[]
    def event(room,identity,kind,price,money,tick,channel):
        key=product(kind)
        if not key or not identity:
            uncertain.append(dict(room=room,frame=tick,input=channel,reason='incomplete identity'));return
        q=offers.setdefault((room,identity,key),dict(room=room,instance=identity,item=key,
                     states=[],decisions=[],orders=[],prices=set(),affordable=False))
        q['prices'].add(price)
        q['affordable']|=money>=price
        return q
    for s in samples:
        t=s['frame'];r=s['room'];wallet=s['darkQuartz']
        require(t>last and t<len(mask),'state range')
        last=t
        if t and s['sampled']==(1<<18)-1:require(s['held']==mask[t-1],'previous input')
        elif t:skipped+=1
        known=s.get('unlocked')
        if known is not None:
            now=set(known)
            for key in sorted(now-all_known):
                changes.append(dict(frame=t,room=r,item=key,balance=wallet))
            if before-now:uncertain.append(dict(frame=t,room=r,reason='missing earlier gear',keys=sorted(before-now)))
            all_known|=now;before=now
        labels=s.get('currency')or[]
        objects={}
        for j,c in enumerate(labels):
            if c!=KEY:continue
            ids=s.get('objectIds')or[];goods=s.get('stock')or[];prices=s.get('prices')or[]
            if min(len(ids),len(goods),len(prices))<=j:
                uncertain.append(dict(frame=t,room=r,reason='parallel arrays'));continue
            if prices[j]<=0:continue
            q=event(r,ids[j],goods[j],prices[j],wallet,t,'state')
            if q is None:continue
            q['states'].append(dict(frame=t,balance=wallet,price=prices[j],index=j))
            objects[(ids[j],q['item'])]=prices[j]
        slots[t]=(r,wallet,objects,known)
    for entry in decisions:
        t=entry['frame'];r=entry['room'];balance=entry['quartz'];chosen=entry.get('chosen')or''
        require(0<=t<len(mask),'decision range')
        selected=chosen.startswith('act unlock ')
        if selected:attempts.append(t)
        relevant=[]
        for b in entry.get('bids')or[]:
            if b.get('currency')!=KEY or b.get('price',0)<=0:continue
            q=event(r,b.get('id'),b.get('offer'),b['price'],balance,t,'bid')
            if q is None:continue
            q['decisions'].append(dict(frame=t,balance=balance,action=b['action'],value=b['value'],
                price=b['price'],index=b['index'],reason=b.get('reason',''),support=b.get('extra',''),chosen=chosen))
            if selected and chosen=='act '+b['action']:relevant.append((q,b))
        if not selected:continue
        if len(relevant)!=1:
            uncertain.append(dict(frame=t,room=r,reason='ambiguous attempt',matches=len(relevant)));continue
        q,b=relevant[0];q['orders'].append(t);key=q['item']
        index=(q['instance'],key);seen=slots.get(t)
        at_price=bool(seen and seen[0]==r and seen[1]==balance and seen[2].get(index)==b['price'])
        absent=bool(seen and seen[3] is not None and key not in seen[3])
        gain=next((g for g in changes if g['frame']>t and g['item']==key),None)
        within=bool(gain and gain['room']==r)
        paid=balance-gain['balance'] if within else None
        updates=[money for tick,(room,money,_,_)in slots.items() if within and t<tick<gain['frame']and room==r]
        constant=all(money==balance for money in updates)
        present=key in set(warm)&set(cold) and key not in old
        fired.append(dict(frame=t,room=r,item=key,instance=q['instance'],command=mask[t],
            sent=bool(mask[t]&2048),matching=at_price,before_absent=absent,before=balance,
            observed=gain,within=within,interim_unchanged=constant,debit=paid,price=b['price'],persisted=present))
    for f in fired:
        q=offers[(f['room'],f['instance'],f['item'])]
        unique=bool(f['observed'])and sum(u['observed']==f['observed']for u in fired)==1
        f['strong']=bool(unique and f['within']and f['sent']and f['matching']and f['before_absent']and
          f['interim_unchanged']and f['debit']==f['price']and f['persisted']and len(q['prices'])==1)
    for q in offers.values():
        q['prices']=sorted(q['prices'])
        q['state_only']=bool(q['states']and not q['decisions'])
        q['bid_only']=bool(q['decisions']and not q['states'])
        q['last_reason']=q['decisions'][-1]['reason']if q['decisions']else None
        q['reordered']=len({a['index']for a in q['states']+q['decisions']})>1
    acquired=set(cold)-set(old)
    confirmed={f['item']for f in fired if f['strong']}
    return dict(offers=list(offers.values()),attempts=attempts,confirmed=sorted(confirmed),actions=fired,
          observed=changes,other=uncertain,removed=sorted(set(old)-set(cold)),added=sorted(acquired),
          missing_proof=sorted(acquired-confirmed),warm_only=sorted(set(warm)-set(cold)),
          late_only=sorted(set(cold)-set(warm)),skipped_inputs=skipped,
          summary=dict(visible=len(offers),state_only=sum(z['state_only']for z in offers.values()),
            bid_only=sum(z['bid_only']for z in offers.values()),affordable=sum(z['affordable']for z in offers.values()),
            reindexed=sum(z['reordered']for z in offers.values()),attempts=len(attempts),added=len(acquired),
            paid_and_retained=len(confirmed),debit=sum(f['debit']for f in fired if f['strong'])))

def analyze(root,tag):
    require(tag.isascii()and tag.replace('_','').isalnum(),'key')
    folder=root/'原生轨迹27'/tag;warm=folder/'play-0001';lab=tag.startswith('newgoal27_')
    review=root/('同档换目标27'if lab else'回城时限27')/(tag+'.review.json')
    verified=read(review)
    require(verified['technical']and verified['report']==sha(folder/'report.json'),'completed review')
    clients=warm/'states.jsonl.gz';commands=warm/'actions.bin';log=warm/'decisions.jsonl'
    cold=folder/'reopen-0001/observed.json';initial=folder/'initial/observed.json';episode=warm/'episode.json'
    require(verified['cold']==sha(cold)and verified['controls'if lab else'inputs']==sha(commands)
       and verified['states'if lab else'trace']==sha(clients),'observations')
    end=read(episode);initial_keys=read(initial)['unlocked']
    mask=[x[0]for x in struct.iter_unpack('<I',commands.read_bytes())]
    require(len(mask)==end['end']['frame'],'full command stream')
    with gzip.open(clients,'rt',encoding='utf-8-sig')as src,log.open('r',encoding='utf-8-sig')as decisions:
        result=reconcile(map(json.loads,src),map(json.loads,decisions),mask,
                       initial_keys,end['world']['unlocked'],read(cold)['unlocked'])
    require(result['added']==sorted(verified['additions'if lab else'unlocks']),'permanent change')
    print(tag,result['summary'],len(result['other']),result['added'],result['missing_proof'])
    return dict(tag=tag,review=sha(review),inputs={f.name if f!=initial else 'initial':sha(f)
             for f in (initial,cold,episode,log,clients,commands)},result=result)
def run(root,name,labels):
    require(name.isascii()and name.replace('_','').isalnum()and labels and len(set(labels))==len(labels),'report')
    data=dict(study=sha(next(root.glob('61-*.md'))),code=sha(Path(__file__)),
          episodes=[analyze(root,k)for k in labels],scope='Campaign snapshots are sparse. A confirmed debit requires a matching price and later persistent item. Balance movement between observations may still hide another trade. No best-policy inference.')
    p=root/(name+'.json')
    if p.exists():require(read(p)==data,'repeat')
    else:
        with p.open('x',encoding='utf8')as f:json.dump(data,f,ensure_ascii=False,indent=1,allow_nan=False)
if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2],sys.argv[3:])
