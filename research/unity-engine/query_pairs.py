"""Recompute the paired actor observation timings and the scope of object-order checks."""
import statistics,math,sys,json,hashlib
from pathlib import Path
from collections import defaultdict
def ensure(v,msg):
    if not v:raise ValueError(msg)
def compute(doc):
    ensure(doc['schema']=='actor-query/v1' and set(doc['studies'])=={'speed','dual','stages'},'coverage')
    ids=set();trace={};control={};results={};batch=defaultdict(list)
    for level,study in doc['studies'].items():
        checked=candidates=frames=0;inclusive=cpu=active=0;counts=defaultdict(int)
        expected={'dual':6,'stages':2,'speed':16}[level]
        ensure(len(study['rows'])==expected and study['program']==doc['program'],'sealed cohort')
        for v in study['rows']:
            ident=v['receipt'];mode=v['mode'];case=v['case']
            ensure(ident not in ids and len(ident)==64 and v['valid']and v['workers']==1,'client')
            ensure(0<v['n']<=v['limit'] and v['steps']>=0 and v['ending'] in ('budget','death','stop','victory'),'progress')
            ensure(0<v['elapsed']<=v['inclusive']and min(v['cpu'],v['reading'],v['p99'],v['private'])>0,'costs')
            ids.add(ident);counts[case]+=1;frames+=v['n'];cpu+=v['cpu'];active+=v['elapsed'];inclusive+=v['inclusive']
            ensure(v['calls']==v['checked']+v['used']and min(v['used'],v['checked'])>=0 and v['faults']==0,'query counts')
            if mode=='off':ensure(v['calls']==0,'unchecked reference')
            elif mode=='dual':ensure(v['used']==0 and v['checked']>0 and level!='speed','full audit')
            elif mode=='guarded':ensure(v['checked']>0 and v['used']>0,'sampled audit')
            else:raise ValueError('lookup method')
            checked+=v['checked'];candidates+=v['used']
            if case in ('tree','hero'):
                ensure(v['aligned']and v['n']==v['limit']==(6000 if case=='tree'else 12000),'outcome')
                ensure(trace.setdefault(case,v['actions'])==v['actions'],'different decisions')
                if mode!='off':ensure(control.setdefault(case,v['calls'])==v['calls'],'query count changed')
            if level=='speed':
                ensure(mode in ('off','guarded')and case in ('tree','hero'),'measurement arm')
                batch[case].append(v)
            else:ensure(mode=='dual','audit arm')
        needed={'speed':dict(tree=8,hero=8),'dual':dict(tree=1,hero=1,chimera=1,twins=1,castle=1,mirror=1),
                'stages':dict(castle=1,mirror=1)}
        ensure(dict(counts)==needed[level],'case mix')
        results[level]=dict(clients=expected,frames=frames,checked=checked,used=candidates,active=active,cpu=cpu,inclusive=inclusive)
    effects={}
    for case,rows in batch.items():
        def values(v):
            t={k:v[k]for k in ('cpu','inclusive','p99','reading','private','mean','p95','plan')}
            return dict(t,rate=v['n']/v['elapsed'],cold=v['n']/v['inclusive'])
        pairs=[];levels={}
        for arm in ('off','guarded'):
            subset=[values(r)for r in rows if r['mode']==arm]
            ensure(len(subset)==4,'replicates')
            levels[arm]={k:statistics.geometric_mean(v[k]for v in subset)for k in subset[0]}
        for i in range(0,len(rows),2):
            subset={v['mode']:values(v)for v in rows[i:i+2]}
            ensure(set(subset)=={'off','guarded'},'opposed pair')
            pairs.append({k:subset['guarded'][k]/subset['off'][k]for k in subset['off']})
        ensure(sum(v['mode']=='off'for v in rows[::2])==2,'order')
        ratios={k:statistics.geometric_mean(p[k]for p in pairs)for k in pairs[0]}
        eligible=ratios['rate']>1.03 and ratios['p99']<=1.10 and ratios['cpu']<=1.10
        effects[case]=dict(pairs=pairs,ratio=ratios,levels=levels,eligible=eligible)
    return dict(stages=results,effects=effects)
def verify(x):
    result=compute(x)
    ensure(result==x['summary'],'summary')
    return result
def reduce(e):
    def read(f):return json.loads(f.read_bytes())
    def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
    doc=dict(schema='actor-query/v1',studies={},scope='Identical trajectories for the two paired short workloads. The native return is kept on every dual-control call and sampled in the guarded comparison. No assertion of equality for all unobserved game states, GUI or long campaigns. No isolated engine gain inferred from these actor measurements.')
    for level in ('dual','speed','stages'):
        tag='lookup_'+level+'27';f=e/'核验'/(tag+'_queries.json');q=read(f)
        ensure(q['level']==level and q['source']==digest(e/'work'/(tag+'.json')),'plan')
        book=e/'work'/(tag+'-receipts')
        rows=[]
        for z in q['rows']:
            a=book/(z['label']+'.verified.json');t=read(a);c=z['checks'];p=c.get('summary',{})
            ensure(z['evidence']==digest(a)and z==read(book/(z['label']+'.query.json'))and t['accepted']and
                t['actual']==z['frames']and t['active_hz']==z['rate']and math.isclose(t['actual']/t['active_s'],z['rate']),'dispatch')
            controls=t['controls']
            rows.append(dict(mode=c['method'],checked=p.get('sampled',0),used=p.get('used',0),faults=p.get('faults',0),
                calls=c['calls']or 0,case=z['case'],n=t['actual'],limit=t['target'],steps=controls['fixed_steps'],
                aligned=z['aligned'],actions=t['measurement']['actions.bin'],receipt=z['evidence'],valid=z['passed'],ending=t['terminal'],
                elapsed=t['active_s'],inclusive=t['inclusive'],cpu=t['cpu_s'],workers=t['workers'],private=t['safety']['peak_private'],
                mean=controls['mean_us'],p95=controls['p95_us'],p99=z['p99'],reading=z['reading'],plan=controls['instrumented_us']['planning']))
        doc['studies'][level]=dict(source=digest(f),program=q['build'],rows=rows)
        doc.setdefault('program',q['build'])
    out=doc['summary']=compute(doc)
    for c,t in read(e/'核验/lookup_speed27_queries.json')['effects'].items():
        ensure(all(math.isclose(v,out['effects'][c]['ratio'][k],rel_tol=1e-11)for k,v in t['ratio'].items()),'independent comparison')
    return doc
if __name__=='__main__':
    v=verify(json.loads(Path(sys.argv[1]).read_bytes()))
    print(v['stages'])
    for k,t in v['effects'].items():print(k,t['ratio'])
