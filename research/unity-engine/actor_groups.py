"""Bounded native clients making all of their own decisions.
Separate from fixed-action throughput and the previous formal panel.
"""
from actor_study import PlayerClient,Pool,survey,binding,recheck
from engine_run import *
from real_capacity import layout,cpus,Placement,allowance,ENV_KEYS
from staggered_boot import TitleGate
from engine_bench import solution

EXTRA=2752
CASES={'tree':6000,'hero':12000}
def scripts():
    return {**binding(),**{n:sha(here/n)for n in ('actor_groups.py','actor_group_audit.py','actor_pairs.py',
        'intake_alignment.py','staggered_boot.py','engine_bench.py','cohort_contract.py','evidence.py')}}
def references():
    e=envroot('SKUL_EVIDENCE')
    a=e/'核验/actor_jobs26b_result.json';b=e/'核验/actor_jobs26b_pairs.json'
    x=read(a);y=read(b)
    must(x['accepted']and x['software']==binding()and y['raw']==sha(a)and
      all(s['comparable_projection']and s['identical_sparse_logs']for s in y['data']),'single case support')
    root,prog=recheck('playerverify26b')
    must(prog['dll']==x['program']and prog['player']==x['player'],'unchanged actor')
    return dict(result=sha(a),comparisons=sha(b),program=x['program'],player=x['player'],build=sha(root/'manifest.json'))
def placement(width):
    return dict(width=width,placement='group'if width>=2 else'os',depth=1 if width==1 else 2,gap=0. if width==1 else 1.25)
def bounds(prior,case):
    e=envroot('SKUL_EVIDENCE')
    if not prior:return Guard()
    peaks=[];samples=set();widths=set()
    for n,value in prior.items():
        p=e/'核验'/(slug(n)+'_players.json');x=read(p)
        must(sha(p)==value and x['approved']and x['scripts']==scripts()and x['sources']==references(),'previous support')
        for q in x['groups']:
            if q['case']!=case or q['width']<2:continue
            must(q['applied']==placement(q['width'])and q['comparable']and q['receipt']not in samples,'same workload')
            samples.add(q['receipt']);peaks.append(q['peak']);widths.add(q['width'])
    must(len(samples)>=4 and {2,3}<=widths,'calibration support')
    return solution(max(peaks))
def prepare(key,until,prior=()):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    must(time.time()<until<=time.time()+86400 and len(prior)<=5,'time range')
    support={slug(k):sha(e/'核验'/(k+'_players.json'))for k in prior}
    levels=[];budgets={}
    if not prior:
        first=[('tree',1),('hero',1),('hero',2),('tree',2),('tree',3),('hero',3)]
        levels=first+first[::-1]
    else:
        last=read(e/'核验'/(prior[-1]+'_players.json'))
        width=last['maximum']+1
        must(4<=width<=8 and last['approved']and last['next_width']and len(prior)==width-3,'preceding width')
        order=['tree','hero','hero','tree']
        if width%2:order=['hero','tree','tree','hero']
        levels=[(c,width)for c in order]
    roster=read(e/'基准/design02.json')['cases']
    for case in CASES:budgets[case]=dataclasses.asdict(bounds(support,case))
    runs=[]
    for c,n in levels:
        for i in range(1,n+1):cpus(layout(),placement(n)['placement'],i)
        runs.append(dict(label=slug(f'{key}_{len(runs):02d}_w{n}'),case=c,work=CASES[c],initial=roster[c],**placement(n)))
    save(e/'work'/(slug(key)+'.json'),dict(issued=stamp(),until=until,topology=layout(),sources=references(),previous=support,scripts=scripts(),
       runs=runs,budgets=budgets,margin=EXTRA,design=sha(e/'基准/design02.json'),installation=sha(e/'基准/installation.json'),
       replicas={str(j):sha(d/'instances'/str(j)/'prepared.json') for j in range(1,max(z['width']for z in runs)+1)},
       criterion='Independent real actors. Require calibrated memory guards, correct closure, full input and frame coverage, exact action and measured observation projection against the single-worker source and a matching sparse state journal. No change to policies or formal study. Extend one width only with the same game and software, active improvement above 3% in at least one workload, neither active ratio below .95 and neither CPU nor p99 above 1.25 of previous width. No inference of equivalent game state beyond measured fields.'))
    print('REGISTERED',key,len(runs),sum(t['width']for t in runs),sum(t['width']*t['work']for t in runs),[g['instance']for g in budgets.values()])
def links(name,index):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');f=e/'work'/(slug(name)+'.json');q=read(f)
    must(q['sources']==references()and q['scripts']==scripts()and layout()==q['topology']and q['margin']==EXTRA
        and q['design']==sha(e/'基准/design02.json')and q['installation']==sha(e/'基准/installation.json'),'intake')
    r=q['runs'][index];g=bounds(q['previous'],r['case'])
    must(dataclasses.asdict(g)==q['budgets'][r['case']]and r['work']==CASES[r['case']]and
        all(r[k]==v for k,v in placement(r['width']).items())and r['initial']==read(e/'基准/design02.json')['cases'][r['case']],'plan')
    return d,e,f,q,r,g,e/'work'/(name+'-receipts')
def idle(d,e,q,r):
    w=envroot('SKUL_REGISTER')
    must(time.time()<q['until']and not any((base/'STOP').exists()for base in (d,e,w))and
      sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'] and
      not any((p.info['name']or'').lower()=='skul.exe'for p in psutil.process_iter(['name'])) and
      not any(k in os.environ for k in ENV_KEYS)and not (e/'实验'/r['label']).exists(),'no idle lease')
    for k,v in q['replicas'].items():
        h=d/'instances'/k;must(sha(h/'prepared.json')==v and not list((h/'Skul/BepInEx/plugins').iterdir()),'replica')
def preflight(key,index):
    d,e,f,q,r,g,book=links(key,index);page=None;windows=[];streak=0
    work=needed_disk(r['work'],1,1,1)
    for _ in range(6):
        idle(d,e,q,r)
        rows=[s['facts']for s in survey(d,e,8,.36,g)['readings']]
        if page is None:page=rows[0]['page_total']
        checks=[allowance(g,x,[],r['width'],EXTRA,work,e.drive[0])for x in rows]
        values=[x['available']for x in rows]
        steady=max(values)-min(values)<=384 and all(x['page_total']==page for x in rows)
        ok=steady and not any(t['causes']for t in checks)
        windows.append(dict(points=rows,checks=checks,ok=ok));streak=streak+1 if ok else 0
        if streak>=2 or any(x['page_total']!=page for x in rows):break
        if not ok and any('additional margin'in c['causes']for c in checks):break
    return dict(study=sha(f),when=stamp(),windows=windows,ok=streak>=2,disk=work,page=page,guard=dataclasses.asdict(g),index=index)
def lane(h,opt,sync,index,q,r):
    directory=h.out/('slot%02d'%index);directory.mkdir()
    save(directory/'start.json',r['initial']['wallet'])
    game=PlayerClient(h,index,directory,opt);gate=Placement(h,index,r,q,sync);opened=time.perf_counter()
    try:
        game.launch()
        must(game.binary==q['sources']['program'],'real actor')
        gate.wait(150)
        state=episode(game,directory,0)
    except BaseException:
        gate.abort();raise
    finally:status=game.close()
    must(status['exited']and status['removed']and not status['code']and not status['forced']and not status['error'],'exit')
    return dict(slot=index,records=[state],wall=time.perf_counter()-opened)
def child(key,index):
    d,e,p,q,r,g,book=links(key,index);idle(d,e,q,r)
    intake=book/(r['label']+'.entry.json');entry=read(intake)
    must(entry['ok']and entry['study']==sha(p)and entry['index']==index,'admission')
    n=r['width']
    opt=argparse.Namespace(label=r['label'],case=r['case'],mode='auto',frames=r['work'],threads=1,batch=360,
      slots=n,repeats=1,build='playerverify26b',extra={'LAB_ACTOR_RECEIPT':'1','LAB_CALLBACKS':'1'},
      tape=None,timeout=1200,emit=False,panel=None,envelope=None)
    validate_options(opt)
    h=Pool(r['label'],n,g);h.until=q['until'];h.extra=EXTRA;h.disk_forecast=entry['disk']
    h.launching=TitleGate(h,r['depth'],r['gap'])
    save(h.out/'manifest.json',dict(study=sha(p),intake=sha(intake),program=q['sources']['program'],
           case=r['initial'],options=vars(opt),driver=sha(Path(__file__))))
    try:
        h.open();must(h.base_page==entry['page'],'page capacity changed')
        begin=time.perf_counter();sync=threading.Barrier(n)
        with concurrent.futures.ThreadPoolExecutor(max_workers=n)as pool:
            jobs=[pool.submit(lane,h,opt,sync,i,q,r)for i in range(1,n+1)]
            completed=[j.result()for j in jobs]
        elapsed=time.perf_counter()-begin
        save(h.out/'launch-window.json',dict(depth=r['depth'],gap=r['gap'],entries=h.launching.history,code=sha(here/'staggered_boot.py')))
        save(h.out/'timing.json',dict(at=stamp(),records=completed,wall=elapsed))
    finally:h.close()
    must(not h.halted.is_set(),'safety stop')
def execute(key):
    from actor_group_audit import audit
    d,e,f,q,r,g,book=links(key,0);idle(d,e,q,r);book.mkdir()
    save(book/'protocol.json',dict(sha=sha(f),at=stamp()))
    for i,r in enumerate(q['runs']):
        k=r['label'];v=preflight(key,i);save(book/(k+'.entry.json'),v)
        if not v['ok']:print('HELD',i,k,v['windows'][-1]['checks'][-1],flush=True);return
        print('START',i,k,stamp(),flush=True);start=time.perf_counter()
        test=subprocess.run([sys.executable,'-B','-u',str(Path(__file__)),'child',key,str(i)],cwd=here,
           capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        h=e/'实验'/k;(book/(k+'.out')).write_bytes(test.stdout+test.stderr)
        save(book/(k+'.json'),dict(code=test.returncode,study=sha(f),at=stamp(),dispatch=time.perf_counter()-start,
           members={n:sha(h/n)for n in ['timing.json','safety.json','manifest.json','preflight.json','launch-window.json']if(h/n).exists()}))
        if test.returncode:print('INCOMPLETE',i,k,(test.stdout+test.stderr)[-480:].decode('utf8','replace'),flush=True);return
        group=audit(key,i);save(book/(k+'.verified.json'),group)
        print('CHECK',i,k,group['comparable'],group['frames'],round(group['rate'],1),round(group['peak'],1),flush=True)
        if not group['comparable']:print('DIVERGENCE',k,flush=True);return
    print('PASS COMPLETE',key,len(q['runs']),stamp(),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='child':child(sys.argv[2],int(sys.argv[3]))
    elif sys.argv[1]=='plan':prepare(sys.argv[2],float(sys.argv[3]),sys.argv[4:])
    else:execute(sys.argv[1])
