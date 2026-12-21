"""Summarize event-level intervention, command readback and observed responses.
General numeric pairing is separated from this game's concept of an attack.
"""
from decision_evidence import require,summary,evaluate
from collections import Counter,defaultdict
from statistics import median,mean
from math import isclose
from pathlib import Path
import json,sys,gzip,csv
from rep_metrics import ci
ATTACK={'basic','skill_1','skill_2','essence'}
def delta(x,key):
    q=[t for t in x['effects']if t['metric']==key]
    require(len(q)==1,'metric missing')
    return q[0]['value']
def mean_or_unknown(data):
    entries=[v for v in data if v is not None]
    return mean(entries)if entries else None
def describe(observations,rows,combat):
    require(len(observations)==len(rows)==len(combat),'row count')
    counters=Counter();by=defaultdict(list);seen=Counter()
    goals=summary(rows)
    for e,r,f in zip(observations,rows,combat,strict=True):
        require(e['request']==r['request']and type(f)is bool,'response mapping')
        accepted=r['ruling']=='admit'
        role=e['branch']
        conflict=role=='guard'and bool(set(e['prior_option'])&ATTACK)
        if role=='direct':require(e['prior_option']is None,'upstream direct proposal baseline')
        outgoing=next(s['command']for s in e['stages']if s['name']=='sent')
        opening=e['adapter']['attack_opening']
        z=r['transition']is True;read=r['read']is True
        queued=r['path']=='scheduled';sent=r['dispatch']is not None
        attack=bool(set(outgoing)&ATTACK)
        price=e['adapter']['would_veto']
        if e['ruling']=='reject':require(price is not False,'price without veto sign')
        seen[r['status']]+=1
        categories=dict(proposed=True,guard=role=='guard',direct=role=='direct',admitted=accepted,rejected=r['ruling']=='reject',
            response=z,dispatch=sent,ack=read,scheduled=queued,raw=r['raw']is True,quote_unknown=price is None,
            price=price is True,conflict=conflict,conflict_response=conflict and z,conflict_no_attack=conflict and not attack,
            opening=opening,opening_response=opening and z,kept_attack=conflict and attack,delayed_confirmed=z and queued,
            competing=r['status']in('disputed_dispatch','disputed_response','competing_command'),
            previous=r['status']in('already_held','response_already_active'))
        for k,v in categories.items():
            counters[k]+=int(v)
            if f:counters[k+'_combat']+=int(v)
        for name,hit in [('rejected',r['ruling']=='reject'),('accepted',accepted),('confirmed',z),
                     ('conflicting',conflict),('conflicting_confirmed',conflict and z),('prioritized_attack',conflict and attack)]:
            if hit:
                by[name].append([delta(e,'gross_harm'),delta(e,'gross_output')])
    conditions={}
    for name,samples in by.items():
        d,e=zip(*samples)
        conditions[name]=dict(n=len(samples),known_harm=sum(x is not None for x in d),
            known_output=sum(x is not None for x in e),harm=mean_or_unknown(d),output=mean_or_unknown(e))
    return dict(goals=goals,count=dict(counters),statuses=dict(seen),follow=conditions)
def unit(data,source):
    k=data['analysis']['count'];get=lambda name:k.get(name,0)
    d=data['denominator']
    def frac(a,b):return a/b if b else None
    require(source['name']==data['name']and source['combat']==d['combat']and
       source['package']==data['source']and source['verified'],'changed source')
    require(get('proposed')==source['direct_bid']+source['guard_bid'],'branch count')
    out={k:source[k]for k in ('case','cell','win','status','combat','active','harm_min','output_min','attempted_share','dash_rate','play_seconds')}
    for field in ('proposed','guard','direct','response','conflict','conflict_response','conflict_no_attack','kept_attack',
                  'opening_response','scheduled','rejected','price','delayed_confirmed','previous','competing'):
        out[field+'_rate']=frac(3600*get(field+'_combat'),d['combat'])
    out.update(any_price=int(get('price')>0),any_rejection=int(get('rejected')>0),
       attack_start_rate=frac(d['attack_starts']*3600,d['combat']),attack_input_share=frac(d['attack_keys'],d['combat']),
       stall=int(source['status']=='stalled'),limit=int(source['status']=='limit'),
       emitted=get('dispatch'),recognized=get('ack'),confirmed=get('response'),raw_naive=get('raw'),
       inactive=get('proposed')-get('proposed_combat'),changes=data['differences'],by_status=data['analysis']['statuses'],
       counts=k,conditional=data['analysis']['follow'],exposure=float(d['combat']/3600),conditions=data['analysis']['goals'])
    return out
CONTRASTS=[('gate','base'),('joint','weights'),('weights','base'),('joint','gate'),('joint','base')]
TITLES={'base':'B','weights':'W','gate':'G','joint':'J'}
def aggregate(units,cfg):
    result={};fields=['win','harm_min','output_min','attempted_share','dash_rate','attack_start_rate','attack_input_share',
        'proposed_rate','guard_rate','direct_rate','response_rate','conflict_rate','conflict_response_rate',
        'conflict_no_attack_rate','kept_attack_rate','opening_response_rate','scheduled_rate','rejected_rate','price_rate',
        'delayed_confirmed_rate','previous_rate','competing_rate','any_price','any_rejection','stall','limit']
    seen={};all_keys=set(cfg['front']+cfg['held'])
    for row in units:
        pair=(row['case'],row['cell'])
        require(pair[0]in all_keys and pair[1]in TITLES and pair not in seen,'cell identity')
        seen[pair]=row
    for mode in ('front','held','all'):
        keys=cfg[mode] if mode!='all'else cfg['front']+cfg['held']
        block=dict(exposed={},paired={},experimental_units=len(keys),complete=sum(all((k,c)in seen for c in TITLES)for k in keys))
        for a in TITLES:
            points=[seen[i,a]for i in keys if(i,a)in seen]
            if not points:continue
            total=Counter();unk=Counter();prior=Counter()
            for p in points:
                total.update(p['counts']);unk.update(p['by_status']);prior.update(p['changes'])
            following={}
            for k in ('accepted','rejected','confirmed','conflicting','conflicting_confirmed','prioritized_attack'):
                data=[p['conditional'][k]for p in points if k in p['conditional']]
                following[k]=dict(units=len(data),samples=sum(x['n']for x in data),
                   harm=mean_or_unknown(z['harm']for z in data),output=mean_or_unknown(z['output']for z in data),
                   known_harm=sum(x['known_harm']for x in data),known_output=sum(x['known_output']for x in data))
            block['exposed'][a]=dict(n=len(points),counts=dict(total),summary=dict(unk),changes=dict(prior),
                any_price=sum(p['any_price']for p in points),any_rejection=sum(p['any_rejection']for p in points),
                mean={f:mean_or_unknown(p[f]for p in points)for f in fields},conditional=following)
        for a,b in CONTRASTS:
            name=TITLES[a]+'-'+TITLES[b];episodes=[i for i in keys if (i,a)in seen and (i,b)in seen]
            if not episodes:continue
            p=dict(complete=len(episodes),delta={},cases=episodes)
            for f in fields:
                x=[seen[i,a][f]-seen[i,b][f]for i in episodes if seen[i,a][f]is not None and seen[i,b][f]is not None]
                p['delta'][f]=dict(n=len(x),mean=mean_or_unknown(x),interval=ci(x,401932))
            block['paired'][name]=p
        result[mode]=block
    return result
