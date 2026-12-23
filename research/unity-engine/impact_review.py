"""Count gross counter changes, net receiver health and direct player attribution independently.
Compatible with both old and identity-aware observers. No actor guesses from target names.
"""
from damage_audit import *
from collections import Counter
from engine_run import read,save,envroot,slug,sha,stamp
from pathlib import Path
import itertools

def eq(a,b):
    return math.isclose(a,b,abs_tol=1.e-5,rel_tol=1.e-8)

def fact(hit,before,after,trace):
    owner=[x for x in trace if x['phase']=='after']
    pre=[x for x in trace if x['phase']=='contact']
    must(len(owner)==len(pre)==hit['targets'],'source count')
    need=('actorClass','actorKey','actorId','receiverClass')
    if all(k in owner[0] for k in need):
        source=[tuple(p[k] for k in need)for p in owner]
        pre_source=[tuple(p[k] for k in need)for p in pre]
        groups=sorted(set(x[0]for x in source))
        actors={x[1]for x in source}
        if source!=pre_source:status='changed'
        elif not all(x[0]and int(x[2]) for x in source):status='unknown'
        elif groups==['Player']:status='direct'
        elif 'Player'in groups:status='mixed'
        elif 'PlayerMinion'in groups:status='minion_or_mixed'
        else:status='other'
    else:
        must(not any(k in owner[0]for k in need),'partial source')
        groups=[];actors=set();status='legacy'
    recorded=sum(after[k]-before[k] for k in ('physicalDealt','magicDealt','otherDealt'))
    hp=sum(hit['receiver']);gross=hit['change']
    method=('recorded'if eq(hp,recorded)else 'uncredited' if eq(recorded,0.)else 'other')
    excess='equal' if eq(hp,gross)else 'high' if gross>hp else 'low'
    return dict(tick=hit['tick'],targets=[s['key']for s in owner],source=status,actor_classes=groups,actor_keys=sorted(actors),
        hp=hp,credited=recorded,gross=gross,code=method,relation=excess,death=hit['deaths'],
        before_contact=sum(float(x['value'])for x in pre),critical=False)

def trial(folder,prior):
    t=Trace(folder/'slot01')
    must(t.num==prior['frames']and proof(t.slot)['complete'],'frame audit')
    eligible={q['tick']:q for q in prior['measurements']}
    must(len(eligible)==prior['eligible'].get('eligible',0),'case count')
    by_time=defaultdict(list)
    for row in events(t):by_time[int(row['tick'])].append(row)
    rows=[]
    with gzip.open(t.witness,'rb')as stream:
        before=json.loads(next(stream))
        for tick,buf in enumerate(stream):
            after=json.loads(buf)
            if tick in eligible:
                item=one(tick,before,after,after['damage']-before['damage'],by_time[tick])
                must(item==eligible[tick]and before['frame']==tick and after['frame']==tick+1,'attribution changed')
                rows.append(fact(item,before,after,by_time[tick]))
            before=after
    must(len(rows)==len(eligible)and before['frame']==t.num-1,'last row')
    return dict(events=sha(t.slot/'events-000.tsv'),state=sha(t.witness),count=len(rows),matches=rows)

def rollup(rows):
    relation=Counter()
    identity=Counter()
    for a in rows:
        relation['/'.join(['death' if a['death']else 'live',a['code'],a['relation']])]+=1
        identity[a['source']+'/'+a['code']]+=1
    def panel(seq):
        return dict(n=len(seq),**{k:sum(x[k] for x in seq)for k in ('hp','gross','credited')})
    return dict(all=panel(rows),cells=relation,sources=identity,groups={
        sub:panel([q for q in rows if q['source']==sub])for sub in sorted({q['source']for q in rows})},
        low_targets=Counter(k for r in rows if r['relation']=='low'for k in r['targets']),
        low_actors=Counter(k for r in rows if r['relation']=='low'for k in r['actor_keys']))

def review(out,keys):
    base=envroot('SKUL_EVIDENCE');p=base/'核验';rows={};unique=set()
    for k in keys:
        f=p/slug(k)/'hit_cost.json';q=read(f);result={}
        must(q['code']==sha(Path(__file__).with_name('damage_audit.py')),'inconsistent health audit')
        for tag,item in q['cases'].items():
            must(tag not in unique,'duplicate launch')
            unique.add(tag)
            result[tag]=trial(base/'实验'/slug(tag),item)
        samples=[j for r in result.values()for j in r['matches']]
        summary=rollup(samples)
        must(summary['all']['n']==q['summary']['all']['events'],'eligibility audit')
        print(k,summary)
        rows[k]=dict(cases=result,totals=summary,link=sha(f),excluded=q['skipped'])
    save(p/(slug(out)+'.json'),dict(program=sha(Path(__file__)),jobs=rows,utc=stamp()))
    print('PASS attribution',len(unique))
if __name__=='__main__':review(sys.argv[1],sys.argv[2:])
