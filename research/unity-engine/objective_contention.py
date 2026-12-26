"""A goal can lose ownership despite the competing selector having no legal target.
Recalculate the observed episode-level denominators and common prefixes.
"""
from collections import Counter
from itertools import combinations
from pathlib import Path
import hashlib,json,sys
def check(x,msg):
    if not x:raise ValueError(msg)
def count(doc):
    rows=doc['attempts'];seen=set()
    check(doc['schema']=='objective-contention/v1'and [s['method']for s in rows]==['presence','action','action','presence'],'order')
    results={m:Counter()for m in ('presence','action')}
    for j,s in enumerate(rows):
        check(s['closed']and s['receipt']not in seen and s['index']==j and len(s['receipt'])==64,'independent attempt')
        check(s['observed']and s['limit']==s['controls'] and s['status']=='paused' and s['eligible_opponents']==0,'exposure')
        check(s['before']==doc['initial']and s['sample_errors']==0,'handoff')
        check(sum(s['responses'].values())==s['interruptions'] and
           all(k in ('search','gate','use')if s['method']=='presence'else k=='probe' for k in s['responses']),'resolution')
        acquired=s['credited_at']is not None
        check((s['after']&s['before'])==s['before']and acquired==bool(s['after']&doc['flag'])and not s['before']&doc['flag'],'reopened')
        check(s['journal_confirmed']==acquired and (not acquired or s['start']<=s['credited_at']<s['limit']),'timing')
        seen.add(s['receipt']);v=results[s['method']]
        v['attempts']+=1;v['controls']+=s['controls'];v['credited']+=int(acquired);v['conflict_ticks']+=s['interruptions']
        v['leave_attempts']+=s['responses'].get('use',0)
    pairs=[tuple(z[:2])for z in doc['prefix']]
    check(pairs==list(combinations(range(1,len(rows)+1),2)),'pair inclusion')
    for i,j,x,y in doc['prefix']:
        check(x is None or 0<=x<min(rows[i-1]['controls'],rows[j-1]['controls']),'prefix')
        check(y is None or 0<=y<min(rows[i-1]['controls'],rows[j-1]['controls']),'local prefix')
    return {k:dict(v) for k,v in results.items()}
def create(path):
    b=path.read_bytes();raw=json.loads(b)
    rows=[]
    for i,q in enumerate(raw['rows']):
        check(q['role']in ('reference','eligible'),'assignment')
        rows.append(dict(index=i,method='presence'if q['role']=='reference'else'action',limit=66000,
            controls=q['actual'],receipt=q['receipt'],closed=True,status=q['trial'],
            before=q['prior'],after=q['final'],interruptions=q['conflicts'],observed=q['eligible'],
            start=q['first'],credited_at=q['observed'],journal_confirmed=q['collected'],
            eligible_opponents=q['interrupted_with_target'],responses=dict(q['advice']),sample_errors=q['unmatched']))
    doc=dict(schema='objective-contention/v1',source=hashlib.sha256(b).hexdigest(),initial=rows[0]['before'],flag=4,attempts=rows,
          prefix=[[x['left'],x['right'],x['global_change'],x['first_action_difference_from_segment']]for x in raw['temporal']],
          scope='One shared native save, two attempts per setting. Outside contact and free-action opportunities a competing target might exist. Ambient dynamics diverge before the event. No win-rate or isolated causal estimate.')
    doc['result']=count(doc)
    return doc
def verify(doc):
    x=count(doc);check(x==doc['result'],'evidence');return x
if __name__=='__main__':print(verify(json.loads(Path(sys.argv[1]).read_bytes())))
