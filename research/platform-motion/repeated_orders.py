"""Consolidate repeated service requests by item, quote, original wallet and confirmed debit."""
import struct
from retail_observation import book,must


def merge_key(record):
    return tuple(record[k]for k in ('id','room','price','cash','unit','offer','action','replacing'))


def bind_orders(attempts,candidates,decisions,gold,room):
    evidence=[];resolved=set()
    last={}
    by_tick={x['t']:x for x in candidates if x['button']and x['group']in ('equipment','refresh')}
    must(len(by_tick)==len(attempts),'submit identity')
    for q in sorted(attempts,key=lambda r:r['t']):
        t=q['t'];intent=by_tick[t];k=merge_key(intent)
        must(q['room']==room[t]and q['wallet']==gold[t]and q['price']>0,'paired quote')
        if q['seen']:
            debit=t+q['first_money']
            must(gold[debit]==gold[t]-q['price']and room[debit]==room[t],'net debit')
            movement=[i for i in range(t+1,debit+1) if gold[i]!=gold[i-1]]
            must(len(movement)==1 and movement[0]==debit and debit not in resolved,'multiple or reused debits')
            resolved.add(debit)
        else:
            debit=None
        prior=last.get(k)
        if prior is not None and prior['debit']is None and t-prior['first']<=240 and all(
              gold[i]==gold[t]and room[i]==room[t]for i in range(prior['first'],t+1)) and not any(
              prior['last']<c['frame']<t and c['chosen'].startswith('act ')for c in decisions):
            prior.update(last=t,debit=debit,proven=q['paired'])
            prior['requests'].append(t)
            continue
        obj=dict(signal=q['group'],first=t,last=t,requests=[t],price=q['price'],cash=q['wallet'],room=q['room'],
                  key=q['action'],index=intent['replacing'],debit=debit,proven=q['paired'])
        evidence.append(obj)
        last[k]=obj
    return evidence


def analyze(folder,proposals,steps):
    header=(folder/'actor.columns').read_text('utf-8-sig').splitlines()[0].split()
    size=8*len(header);file=folder/'actor.f64'
    must(file.stat().st_size==240000*size,'long-profile meter')
    indices={k:header.index(k)for k in ('tick','room','gold','held','requested','sampled')}
    issued=sorted(steps,key=lambda a:a['t'])
    points={};gold={};room={}
    with file.open('rb')as stream:
        for x in issued:
            t=x['t']
            begin=max(0,t-241)
            stream.seek(begin*size)
            for j in range(begin,min(240000,t+241)):
                b=stream.read(size)
                if j in points:continue
                v={k:struct.unpack_from('<d',b,c*8)[0]for k,c in indices.items()}
                must(v['tick']==j and v['sampled']==262143 and v['held']==v['requested'],'normal polling')
                points[j]=v;gold[j]=v['gold'];room[j]=v['room']
            must(int(points[t]['held'])&2048,'observed interaction')
    groups=bind_orders(issued,proposals,book(folder),gold,room)
    must(sum(len(v['requests'])for v in groups)==len(issued),'complete')
    return groups


def stats(sets):
    out={}
    for kind in ('equipment','refresh'):
        data=[dict(x,source=k)for k,rows in sets.items()for x in rows if x['signal']==kind]
        out[kind]=dict(n=len(data),all=sum(len(v['requests'])for v in data),
            requested_slot=sum(len(v['requests'])for v in data if v['index']>=0),
            unique_slot=sum(v['index']>=0 for v in data),number_paid=sum(v['debit']is not None for v in data),
            consequences=sum(v['proven']for v in data),unresolved=[v for v in data if v['debit']is None],
            duplicates=[v for v in data if len(v['requests'])>1])
    return out
