"""Finite long-run comparison: retire complete isolated processes at segment boundaries.
No game mutation or silent replacement segment. Every launcher and cold-start cost counts.
"""
from engine_run import *
from capacity import survey,needed_disk
from async_wait_plan import arm
from service_review import service
from session_health import lane
from poll_service import observation
from endurance import memory_summary,robust
from collections import defaultdict,Counter
from reconcile import receipt
import statistics

def plan(name,until,slots=2,count=24,steps=120000):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    must(time.time()<until<=time.time()+86400 and 1<=slots<=2 and 2<=count<=24 and 60000<=steps<=120000,'bounds')
    source=e/'work/steady_pair25.json';registered=read(source)
    version='polling03';base=registered['jobs'][0];settings=arm('required')
    must(json.loads(base[base.index('--extra')+1])==settings and registered['versions'][version]==sha(d/'builds'/version/'bin/SkulGym.dll'),'preserved program')
    must(base[base.index('--case')+1]=='castle'and int(base[base.index('--frames')+1])==steps,'same task')
    must(not any((p.info['name']or'').lower()=='skul.exe'for p in psutil.process_iter(['name'])),'idle required')
    cap=survey(d,e,samples=10,delay=.4)
    must(cap['ceiling']>=slots,'not enough resources')
    logging=needed_disk(steps,960,1,slots)*count
    must(shutil.disk_usage(e).free/2**20>logging+Guard().data_disk,'volume')
    commands=[]
    for i in range(count):
        tag=slug(f'{name}_{i:02d}')
        must(not(e/'实验'/tag).exists(),'occupied')
        row=list(base);row[0]=tag;row[row.index('--repeats')+1]='1';row[row.index('--slots')+1]=str(slots)
        commands.append(row)
    frozen={k:sha(here/k)for k in ['isolated_intervals.py','poll_service.py','session_health.py','key_review.py','decision_pass.py','endurance.py']}
    save(e/'work'/(slug(name)+'.json'),dict(issued=stamp(),until=until,jobs=commands,audit=frozen,panel_source=sha(source),capacity_observed=cap,
       forecast=logging,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
       versions=registered['versions'],design=registered['design'],purpose='Compare against uninterrupted reuse at a fixed 120k real-input horizon. A worker ends naturally including any ongoing dialogue. Start a new, independently admitted process for the next assigned segment. Preserve every true stop, actual volume, meaningful engagement and startup cost. Engineering load, no scoring.'))
    print('FROZEN independent process boundaries',count,slots,steps,logging)

def one(e,s,r,command):
    name=command[0];home=e/'实验'/name
    profile=read(home/'manifest.json')['options']
    must(profile['mode']=='auto'and profile['extra']==arm('required')and profile['repeats']==1,'configuration')
    metrics,episodes=service(home);slots=metrics['slots']
    b=profile['build']
    meta=read(envroot('SKUL_LAB')/'builds'/b/'calls.json')
    must(metrics['programs']==[s['versions'][b]]*slots and metrics['callback_count']==metrics['controlled_inputs'],'actions')
    obs=observation(home,slots,1,meta,True)
    coverage=memory_summary(home/'resources.jsonl',slots)
    closure=read(home/'safety.json')
    logs=[lane(home/('slot%02d'%i),1,False)for i in range(1,slots+1)]
    issues=Counter()
    for x in logs:issues.update(x['types'])
    q=metrics['resources'];alerts=list(obs['failures'])
    if not all(x['attributed']for x in logs):alerts.append('unaligned log')
    if any(x['metrics']['stalled']or x['metrics']['type_fault']for x in logs):alerts.append('stalled or dialogue coroutine exception')
    if coverage['early']or coverage['gaps_s']['maximum']>2:alerts.append('resource coverage')
    if q['pressure']:alerts.append('reservation margin')
    if any(v for k,v in metrics['sentinels'].items()if k.endswith('faults')):alerts.append('query drift')
    return dict(label=name,elapsed=r['wall'],utc_end=r['at'],active=metrics['wall_active'],clients=slots,queries=metrics['sentinels'],
       inputs=metrics['controlled_inputs'],fighting=obs['counts']['ready_combat'],callback=metrics['callback_count'],physics=metrics['fixed_steps'],
       caps=q['minimum'],peak_private=max(q['peak_private'].values()),peak_total=q['sum_private_peak_observed'],page=q['page_peak'],
       boot=metrics['boot_s'],reset=metrics['reset_s'],cpu_seconds=metrics['aggregate_cpu'],host_cpu=q['CPU_host_mean'],metrics=metrics,
       clock_health=obs,logs=logs,exceptions=issues,issues=alerts,max_sample_gap=coverage['gaps_s']['maximum'],
       safety=sha(home/'safety.json'),sample_count=closure['samples'],terminals=metrics['terminals'])
def summarize(rows):
    results=Counter();errors=Counter();ed=Counter();queries=Counter()
    for q in rows:
        for k in ['clients','elapsed','active','inputs','fighting','physics','callback','cpu_seconds','sample_count']:results[k]+=q[k]
        ed.update(q['terminals']);errors.update(q['exceptions']);queries.update(q['queries'])
    for k in ['inputs','fighting']:
        for f in ['elapsed','active']:results[k+'_per_'+f]=results[k]/results[f]
    return dict(results=results,terminals=ed,logged_exceptions=errors,queries=queries,
         unqualified=[q['label']for q in rows if q['issues']],peak_total=max(r['peak_total']for r in rows),
         peak_private=max(r['peak_private']for r in rows),max_sample_interval=max(r['max_sample_gap']for r in rows),
         low={k:min(q['caps'][k]for q in rows)for k in rows[0]['caps']},
         median_boot=statistics.median(q['boot']['median']for q in rows),median_reset=statistics.median(q['reset']['median']for q in rows),
         trend_per_launch=robust([q['peak_private']for q in rows]),restarts=sum(r['clients']for r in rows[1:]))
def review(key,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');s=read(p)
    must(s['panel_source']==sha(e/'work/steady_pair25.json')and all(sha(here/k)==v for k,v in s['audit'].items()),'source changed')
    rows=[]
    for cmd in s['jobs']:
        r=receipt(e,key,cmd[0]);must(r['exit']==0,'incomplete launch')
        z=one(e,s,r,cmd);rows.append(z)
        print(z['label'],z['inputs'],round(z['elapsed'],2),round(z['peak_total'],1),z['terminals'],len(z['issues']))
    stats=summarize(rows);d=e/'核验'/slug(out);d.mkdir()
    save(d/'rotations.json',dict(source=sha(p),analysis=sha(Path(__file__)),rows=rows,summary=stats,
       note='The outer rate includes launch, reset, shutdown and validation by the host. It excludes offline inspection. Registered work is not an independent evaluation sample. Logged engine exceptions always require separate review even when there is no stall.'))
    print('CHECKED independent clients',stats['results'],stats['terminals'],stats['unqualified'])
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]),*map(int,sys.argv[4:]))
    else:review(*sys.argv[1:3])
