"""An anonymous event ledger for a bounded alternative-target intervention.
This verifies command accounting and acquisition witnesses, not reward optimality.
"""
import json,sys,math,statistics
from pathlib import Path

def require(condition,reason):
    if not condition:raise ValueError(reason)
def tally(out):
    require(out['schema']=='approach-proof/v1','schema')
    rows=out['runs'];require([r['arm']for r in rows]==list('abba'),'interleaved design')
    require(len(set(r['receipt']for r in rows))==4 and len(set(r['actions']for r in rows))==4,'distinct processes')
    arms={}
    for r in rows:
        require(r['n']==28800 and r['ending']=='paused'and r['open']==1 and r['reopened']and not r['observed_mismatch'],'work')
        require(r['samples']>r['unobserved']>=0 and 0<=r['first']<=r['last']<r['changed']<=r['chapter']<r['n'],'clock')
        length=r['last']+1-r['first']
        require(0<=r['flips']<=max(0,r['directed']-1) and r['directed']<=length and 0<=r['wrong']<=r['choices'],'alternation')
        require(len(r['targets'])==2 and len({y['kind']for y in r['targets']})==2,'opportunities')
        for a in r['targets']:
            require(not a['prior'],'already held')
            if a['got']:
                require(a['focus']and a['retained']and r['first']<=a['button']<=r['last']and
                    a['button']<a['seen']<=r['chapter'] and a['seen']-a['button']==a['gap'],'acquisition')
            else:require(not a['retained']and a['seen']is None,'censored')
    for role in 'ab':
        group=[t for t in rows if t['arm']==role]
        arms[role]=dict(turns=[t['flips']for t in group],attempts=[t['use']for t in group],
             acquisition=[sum(p['got']and p['retained']for p in t['targets'])for t in group],
             collecting=[t['last']+1-t['first']for t in group],chapter=[t['chapter']for t in group],
             leaving=[t['changed']-t['first']for t in group])
    delta={k:statistics.mean(arms['b'][k])-statistics.mean(arms['a'][k])for k in arms['b']}
    return dict(arms=arms,change=delta,n=sum(t['n']for t in rows),clients=sum(t['clients']for t in rows),
           cpu=sum(t['cpu']for t in rows),elapsed=sum(t['elapsed']for t in rows),peak=max(t['peak']for t in rows))
def convert(source):
    require(source['verified']and source['local_effect'],'verified comparison')
    runs=[]
    for entry in source['ordered']:
        v=entry['outcome'];c=v['collect']
        runs.append(dict(arm=entry['arm'],receipt=entry['closure'],actions=v['actions'],ending=entry['exit'],
          n=v['controls'],samples=v['samples'],unobserved=v['unconfirmed'],observed_mismatch=v['unmatched'],
          first=c['begin'],last=c['end_exclusive']-1,flips=c['switches'],use=c['attempts'],directed=c['direction'],
          changed=v['exit']['end_exclusive'],chapter=v['first_chapter'],open=v['difficulty'],
          choices=v['selection_events'],wrong=v['last_and_farther'],targets=[
           dict(kind=m['kind'],prior=m['already'],got=m['new'],button=m['preceding_use'],seen=m['seen'],
                 focus=m['focus_at_command'],retained=m['held_at_chapter'],gap=m['latency'])for m in v['effects']],
          clients=3,reopened=True,cpu=entry['cpu'],elapsed=entry['cost_seconds'],peak=entry['peak']))
    out=dict(schema='approach-proof/v1',source=source['protocol'],versions=source['heads'],runs=runs,
       scope='Two repetitions per intervention on one private checkpoint with the same observed categories. Four paused prefixes, no final result. Collection span is between sampled reasons inclusive. Logical controls are not wall seconds or an engine gain.')
    out['summary']=tally(out)
    for arm,v in source['arms'].items():
        r=out['summary']['arms'][arm]
        require(r['turns']==v['switches']and r['collecting']==v['controls']and r['acquisition']==v['held']and r['chapter']==v['entered'],'cross-check')
    return out
def verify(x):
    v=tally(x);require(v==x['summary'],'summary');return v
if __name__=='__main__':print(verify(json.loads(Path(sys.argv[1]).read_bytes())))
