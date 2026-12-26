"""Blocking comparisons of native lookups and the object graph path in the real player."""
from actor_study import *
from actor_query import checked,RAW
from actor_review import audit,load_actor
from actor_pairs import compare
from actor_group_audit import events
import csv,statistics
N={'tree':6000,'hero':12000}
def scope():
    q=read(here/'source.json')
    must(set(q['overlay'])=={'actor_study.py'}and sha(here/'actor_study.py')==q['overlay']['actor_study.py'],'derived driver')
    must(all(sha(here/k)==q['reference'][k]for k in ('engine_run.py','player_build.py','actor_query.py',
       'actor_query_trial.py','actor_review.py','actor_pairs.py','actor_group_audit.py','resources.py','capacity.py',
       'early_warning.py','real_capacity.py','support/QueryAudit.cs.in','support/QueryPolicy.cs.in')),'version')
    return {**binding(),**{k:sha(here/k)for k in ('source.json','actor_pairs.py','actor_group_audit.py')}}
def spec(tag,build,level,until,prior=None):
    e=envroot('SKUL_EVIDENCE');folder,b=checked(build);src=scope()
    must(time.time()<until<=time.time()+86400 and level in ('dual','speed','stages'),'study duration')
    cases=read(e/'基准/design02.json')['cases']
    reference=read(e/'核验/actor_jobs26b_result.json');must(reference['accepted']and reference['player']==b['player'],'reference')
    cohorts=[]
    if level=='dual':
        must(not prior,'first review')
        cohorts=[(c,N[c],'dual')for c in N]+[(c,4800,'dual')for c in ('chimera','twins','castle','mirror')]
    else:
        previous=e/'核验'/(slug(prior)+'_queries.json');proof=read(previous)
        must(proof['scope']==src and proof['passed']and proof['build']==b['dll']and
            proof['level']==('dual'if level=='speed'else'speed'),'qualified next step')
        if level=='speed':
            for block in range(4):
                for j,c in enumerate(N if block%2==0 else reversed(N)):
                    methods=['off','guarded']
                    if (block//2+j)%2:methods.reverse()
                    cohorts.extend((c,N[c],t)for t in methods)
        else:
            cohorts=[(c,38400,'dual')for c in ('castle','mirror')]
    jobs=[dict(label=slug(f'{tag}_{i:02d}'),case=c,frames=n,workers=1,batch=360,initial=cases[c],lookup=t)for i,(c,n,t)in enumerate(cohorts)]
    must(all(not(e/'实验'/r['label']).exists()for r in jobs),'not previously issued')
    save(e/'work'/(slug(tag)+'.json'),dict(at=stamp(),until=until,scope='queries',query_level=level,program=b['dll'],
        player=b['player'],material=sha(folder/'manifest.json'),controller=sha(e/'基准/controller.json'),
        design=sha(e/'基准/design02.json'),study=sha(e/'核验/actor_jobs26b_result.json'),build=build,
        code=binding(),sources=src,allocation=jobs,previous=sha(previous)if prior else None,guard=dataclasses.asdict(Guard()),
        purpose='On the independent player, can rebuilding ordered component lists from loaded scenes reduce actual frame costs? Audit each comparison with original returns first. Keep identical actors, state frequency, physics, input and job workers. Pause at any failed query comparison or changed measured reference. Require both mean paired active ratios above 1.03, CPU and P99 ratios no higher than 1.10. No release or training use.'))
    print('ENROLLED',tag,len(jobs),sum(t['frames']for t in jobs))
def table(f):
    with f.open('rt',encoding='utf-8-sig')as h:return list(csv.DictReader(h,delimiter='\t'))
def inspect(path,method,activation_required):
    top=path/'query-outcome-000.tsv';counts=path/'query-usage-000.tsv'
    if method=='off':
        must(not top.exists()and not counts.exists(),'original path')
        return dict(method=method,calls=None,correct=True)
    outcome,=table(top);kinds=table(counts);keys=[r['kind']for r in kinds]
    m={k:int(outcome[k])for k in ('sampled','used','faults','nativeAfter','firstFault')}
    n=sum(int(r['attempts'])for r in kinds)
    agree=all(int(r['checked'])+int(r['used'])==int(r['attempts'])for r in kinds)
    good=(outcome['mode']==method and n>0 and len(set(keys))==len(keys)and
      m['faults']==m['nativeAfter']==0 and m['firstFault']==-1 and m['sampled']+m['used']==n and
      m['sampled']==sum(int(r['checked'])for r in kinds)and m['used']==sum(int(r['used'])for r in kinds) and
      agree and (m['used']==0 if method=='dual'else m['used']>0 or not activation_required))
    return dict(method=method,correct=good,calls=n,types=len(kinds),summary=m,receipt=sha(top),coverage=sha(counts),reason=outcome['source'])
def detail(tag,i,store=False):
    d,e,p,s,r,book=open_study(tag,i);k=r['label'];path=e/'实验'/k/'slot01'
    meta=read(path.parent/'manifest.json')
    must(s['sources']==scope()and meta['options']['extra']['LAB_QUERY']==r['lookup']and
        s['study']==sha(e/'核验/actor_jobs26b_result.json'),'source and mode')
    job=read(book/(k+'.verified.json'));q=inspect(path,r['lookup'],r['case']in N)
    aligned=None;effects=None
    if r['case']in N:
        tree=r['case']=='tree';index=1 if tree else 4
        ref=e/'实验'/('actor_jobs26b_%02d'%index)/'slot01';expected=read(e/'核验/actor_jobs26b_result.json')['rows'][index]
        must(all(sha(ref/k)==v for k,v in expected['measurement'].items()),'reference sources')
        effects=compare(load_actor(ref),load_actor(path))
        aligned=(job['actual']==r['frames'] and not effects['core']['changes']and sha(ref/'actions.bin')==sha(path/'actions.bin')and
                 events(ref/'states.jsonl.gz')==events(path/'states.jsonl.gz')and expected['progress']==job['progress'])
    accepted=job['accepted']and q['correct']and aligned is not False
    row=dict(label=k,case=r['case'],evidence=sha(book/(k+'.verified.json')),checks=q,aligned=aligned,core=effects,passed=accepted,
        frames=job['actual'],terminal=job['terminal'],rate=job['active_hz'],cpu=job['cpu_s'],inclusive=job['inclusive'],
        reading=job['controls']['instrumented_us']['reading'],p99=job['controls']['p99_us'])
    if store:
        save(book/(k+'.query.json'),row)
        print('CHECK LOOKUP',k,q.get('summary'),q.get('reason'),aligned,round(row['reading'],2),flush=True)
        must(accepted,'unverified trial')
    return row
def report(tag):
    d,e,p,s,r,book=open_study(tag,0);rows=[]
    for i,r in enumerate(s['allocation']):
        k=r['label'];v=audit(tag,i)
        must(v==read(book/(k+'.verified.json')),'native audit')
        row=detail(tag,i);must(row==read(book/(k+'.query.json')),'query audit')
        rows.append(row)
    passed=all(r['passed']for r in rows);effects={}
    if s['query_level']=='speed':
        for c in N:
            series=[r for r in rows if r['case']==c];must(len(series)==8,'complete')
            trials=[]
            for i in range(0,8,2):
                t={r['checks']['method']:r for r in series[i:i+2]}
                must(set(t)=={'off','guarded'},'opposed pair')
                trials.append({k:t['guarded'][k]/t['off'][k]for k in ('rate','cpu','p99','reading','inclusive')})
            ratio={k:statistics.geometric_mean(r[k]for r in trials)for k in trials[0]}
            effects[c]=dict(trials=trials,ratio=ratio)
            passed=passed and ratio['rate']>1.03 and max(ratio['p99'],ratio['cpu'])<=1.10
    save(e/'核验'/(tag+'_queries.json'),dict(source=sha(p),level=s['query_level'],build=s['program'],scope=scope(),
            passed=passed,rows=rows,effects=effects))
    print('VALIDATED',passed,len(rows),sum(t['frames']for t in rows),{k:v['ratio']for k,v in effects.items()})
if __name__=='__main__':
    if sys.argv[1]=='plan':spec(*sys.argv[2:5],float(sys.argv[5]),*sys.argv[6:])
    else:report(sys.argv[1])
