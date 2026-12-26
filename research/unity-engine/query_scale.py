"""Stage a separate actor pool with the qualified scene reader. No training launch path."""
from engine_run import *
from actor_query import checked,modify_driver
from build_probe import replace
from engine_bench import solution
import statistics
BUILD='queryplayer27b'
# These are all previously approved width classes. Extension is sequential.
WIDTHS=(3,4,5,6,7,8)
def deploy(tag):
    dest=envroot('SKUL_LAB')/'temp'/slug(tag)
    must(dest.resolve()==dest and not dest.exists(),'unused')
    dest.mkdir();changed={};original={}
    for p in list(here.glob('*.py'))+list((here/'support').glob('*.in')):
        name=p.relative_to(here).as_posix();f=dest/name;f.parent.mkdir(exist_ok=True)
        original[name]=sha(p)
        if name=='actor_study.py':
            s=modify_driver(p.read_text(encoding='utf8'))
        elif name=='actor_groups.py':
            s=p.read_text(encoding='utf8')
            s=s[:s.index('def references():')]+'from query_scale import references,bounds\n'+s[s.index('def placement('):]
            s=s[:s.index('def bounds(')]+s[s.index('def links('):]
            s=replace(s,"'actor_groups.py','actor_group_audit.py'","'query_scale.py','query_pairs.py','actor_groups.py','actor_group_audit.py'")
            s=replace(s,"build='playerverify26b',extra={'LAB_ACTOR_RECEIPT':'1','LAB_CALLBACKS':'1'}",
              "build=q['sources']['role'],extra={'LAB_ACTOR_RECEIPT':'1','LAB_CALLBACKS':'1','LAB_QUERY':r['lookup']}")
            s=replace(s,"    r=q['runs'][index];g=bounds(q['previous'],r['case'])",
              "    r=q['runs'][index];g=bounds(q['previous'],r['case'])\n    must(r['lookup']in ('off','guarded') and 3<=r['width']<=8,'mode')")
            s=replace(s,"    elif sys.argv[1]=='plan':prepare(sys.argv[2],float(sys.argv[3]),sys.argv[4:])\n","")
        elif name=='actor_group_audit.py':
            s=p.read_text(encoding='utf8')
            s=replace(s,"    expected=read(reference/'actor-config.json')","""    expected=read(reference/'actor-config.json')
    must(expected['application']==read(e/'核验/actor_jobs26b_result.json')['program']
         and opt['extra']['LAB_QUERY']==r['lookup']and opt['build']==s['sources']['role'],'scope')
    expected['application']=s['sources']['program']
    from actor_query_trial import inspect
    lookups=[]""")
            s=replace(s,"        peers.append(len(admitted['peers']))","""        peers.append(len(admitted['peers']))
        lookups.append(inspect(slot,r['lookup'],True))""")
            s=replace(s,"return dict(label=k,receipt=sha(f),lanes=lanes,case=r['case'],width=n,applied=placement(n),launch=check,",
             """return dict(label=k,receipt=sha(f),lanes=lanes,case=r['case'],width=n,applied=placement(n),launch=check,
        lookups=lookups,method=r['lookup'],""")
            s=replace(s,"comparable=all(x['comparable']for x in lanes),","comparable=all(x['comparable']for x in lanes)and all(x['correct']for x in lookups),")
        else:
            shutil.copyfile(p,f);must(sha(f)==original[name],'exact reuse');continue
        f.write_text(s,encoding='utf8',newline='\n');changed[name]=sha(f)
    must(set(changed)=={'actor_study.py','actor_groups.py','actor_group_audit.py'},'workflow changes')
    save(dest/'cohort-source.json',dict(original=original,changed=changed,time=stamp()))
    print('STAGED',len(original),changed)

def references():
    from query_pairs import verify
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    app,v=checked(BUILD);src=here/'cohort-source.json';sealed=read(src)
    must(all(sha(here/k)==h for k,h in sealed['changed'].items())and all(sha(here/k)==sealed['original'][k]for k in
        ('engine_run.py','actor_query.py','actor_query_trial.py','query_scale.py','query_pairs.py','resources.py',
        'capacity.py','real_capacity.py','intake_alignment.py','early_warning.py','staggered_boot.py')),'versions')
    checks=e/'核验/lookup-pairs27.json';x=read(checks);proof=verify(x)
    must(x['program']==v['dll']and all(r['eligible']for r in proof['effects'].values()),'qualified')
    for k,r in x['studies'].items():
        p=e/'核验'/('lookup_'+k+'27_queries.json')
        must(sha(p)==r['source'] and read(p)['passed'],'all audits')
    high=e/'核验/actor8_27_players.json';prev=read(high)
    must(prev['approved']and prev['maximum']==8 and prev['sources']['player']==v['player'],'same actor')
    return dict(role=BUILD,program=v['dll'],player=v['player'],manifest=sha(app/'manifest.json'),source=sha(src),original=sha(high),qualification=sha(checks))
def bounds(prior,case):
    e=envroot('SKUL_EVIDENCE')
    raw=read(e/'核验/lookup-pairs27.json')['studies']['speed']
    levels=[t for t in raw['rows']if t['case']==case]
    must(len(levels)==8 and sum(t['mode']=='guarded'for t in levels)==4,'paired foundation')
    peaks=[t['private']for t in levels]
    seen=set();high=0
    for i,(name,digest)in enumerate(sorted(prior.items(),key=lambda x:read(e/'核验'/(slug(x[0])+'_order.json'))['width'])):
        p=e/'核验'/(slug(name)+'_order.json');result=read(p)
        must(digest==sha(p)and result['version']==references()and result['extend']and result['width']==WIDTHS[i],'chain')
        high=result['width']
        for r in result['groups']:
            if r['case']==case:
                must(r['receipt']not in seen and r['comparable']and r['width']==high,'prior groups')
                peaks.append(r['peak']);seen.add(r['receipt'])
    return solution(max(peaks))

def plan(tag,until,prev=()):
    from actor_groups import CASES,placement,scripts,layout,cpus,EXTRA
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    must(time.time()<until<=time.time()+86400 and len(prev)<len(WIDTHS)and len(set(prev))==len(prev),'prior plan')
    prior={slug(k):sha(e/'核验'/(k+'_order.json'))for k in prev}
    n=WIDTHS[len(prev)];recipe=placement(n)
    for j in range(1,n+1):cpus(layout(),recipe['placement'],j)
    budget={k:dataclasses.asdict(bounds(prior,k))for k in CASES}
    roster=read(e/'基准/design02.json')['cases']
    sequence=[('tree','off'),('tree','guarded'),('hero','guarded'),('hero','off')]
    if n%2==0:sequence=sequence[::-1]
    sequence+=sequence[::-1]
    trials=[]
    for i,(c,method)in enumerate(sequence):
        k=slug(f'{tag}_{i:02d}_w{n}');must(not(e/'实验'/k).exists(),'unused')
        trials.append(dict(label=k,work=CASES[c],case=c,initial=roster[c],lookup=method,**recipe))
    v=dict(issued=stamp(),until=until,topology=layout(),sources=references(),previous=prior,scripts=scripts(),
        runs=trials,budgets=budget,margin=EXTRA,design=sha(e/'基准/design02.json'),installation=sha(e/'基准/installation.json'),
        replicas={str(j):sha(d/'instances'/str(j)/'prepared.json')for j in range(1,n+1)},
        purpose='Two reversed pairs for each workload, closed loop, same guards and actor. All measured projections including controls must agree. Continue only with no order faults, >3% gain for each scene over unmodified search, CPU and P99 no higher than +12%, growth over previous width >3% in at least one scene with neither losing more than 5%.')
    save(e/'work'/(slug(tag)+'.json'),v)
    print('REGISTERED',tag,n,sum(q['work']*n for q in trials),[x['instance']for x in budget.values()])
def summarize(tag):
    from actor_group_audit import links,audit
    from query_pairs import verify
    d,e,p,s,first,g,book=links(tag,0);n=first['width']
    must(n==WIDTHS[len(s['previous'])] and len(s['runs'])==8,'width')
    rows=[]
    for i,r in enumerate(s['runs']):
        a=audit(tag,i)
        must(a==read(book/(r['label']+'.verified.json'))and a['comparable']and a['width']==n,'checked')
        rows.append(a)
    results={};qualified=True;changes=[]
    for c in ('tree','hero'):
        groups=[r for r in rows if r['case']==c]
        must(len(groups)==4 and groups[0]['method']!=groups[2]['method'],'reverse order')
        rates={};ratios=[]
        for method in ('off','guarded'):
            selected=[r for r in groups if r['method']==method]
            must(len(selected)==2,'balanced')
            rates[method]=sum(r['frames']for r in selected)/sum(r['active']for r in selected)
        for t in (0,2):
            pair={r['method']:dict(active=r['rate'],cold=r['cold'],cpu=r['cpu'],p99=r['percentiles']['p99'],private=r['peak']) for r in groups[t:t+2]}
            ratios.append({k:pair['guarded'][k]/pair['off'][k]for k in pair['guarded']})
        estimate={k:statistics.geometric_mean(a[k]for a in ratios)for k in ratios[0]}
        if s['previous']:
            base=max((read(e/'核验'/(k+'_order.json'))for k in s['previous']),key=lambda v:v['width'])['effects'][c]['rates']['guarded']
        else:base=verify(read(e/'核验/lookup-pairs27.json'))['effects'][c]['levels']['guarded']['rate']
        gain=rates['guarded']/base;changes.append(gain)
        qualified=qualified and estimate['active']>1.03 and max(estimate['p99'],estimate['cpu'])<=1.12
        results[c]=dict(pairs=ratios,mean=estimate,rates=rates,previous=gain)
        print(c,n,rates,estimate,gain)
    go=qualified and n<max(WIDTHS)and min(changes)>=.95 and max(changes)>1.03
    save(e/'核验'/(tag+'_order.json'),dict(study=sha(p),version=references(),groups=rows,width=n,effects=results,
       qualified=qualified,extend=go,scope='Measured native groups under two fixed starts and full decision-making, no inference about unseen queries, other layouts, training or win rate.'))
    print('VERIFIED',n,qualified,'next',go)
if __name__=='__main__':
    if sys.argv[1]=='stage':deploy(sys.argv[2])
    elif sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]),sys.argv[4:])
    else:summarize(sys.argv[1])
