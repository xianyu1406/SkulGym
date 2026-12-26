"""Unity capacity experiments. AI input generation is forbidden in this driver.
Full in-engine updates, fixed in-game inputs, state witnesses and real process clocks.
"""
from real_capacity import *
from engine_only_review import inspect_one,projection,Trace,paired
from intake_alignment import verify
from staggered_boot import TitleGate,replay_window
from collections import defaultdict
from statistics import median

def methods():
    required=('engine_grid.py','engine_only_review.py','staggered_boot.py','transition_review.py','async_wait_review.py',
              'real_capacity_review.py','envelope.py','delivery_audit.py','key_review.py','timelines.py')
    return {**source_hashes(),**{k:sha(here/k)for k in required},'engine_bench.py':sha(Path(__file__))}
def donor(case):
    e=envroot('SKUL_EVIDENCE');f=e/'work/layerbase01.json'
    c=next(v for v in read(f)['fixtures']if v['case']==case)
    h=e/'实验'/c['source'];recording=h/'slot01/actions.bin'
    n={'hero':12000,'tree':6000,'combat':12000,'mirror':17280}[case]
    must(c['tape']==sha(recording)and recording.stat().st_size>=n*4 and
         read(h/'manifest.json')['case']==read(e/'基准/design02.json')['cases'][case],'donor')
    return dict(tape=c['tape'],name=c['source'],frames=n)
def knobs(build,extra):
    x=dict(LAB_BOOT='bounded',LAB_BOOT_FIRST='30',LAB_BOOT_LAST='480',LAB_CALLBACKS='1',
         LAB_CLOCK='wall',LAB_DETAIL='1',LAB_INDEX='off',LAB_QUERY='off',LAB_BODY='1',LAB_RANDOM='1',PILOT_DECISION_LOG='no')
    if build!='candidate01':
        x.update(options('original'));x.pop('LAB_WARM');x['LAB_QUERY']='off'
    for k,val in extra.items():
        must(k in ('LAB_LOOP','LAB_WAIT_HZ','LAB_MEMORY','LAB_SLICE_NS','LAB_OBSERVE_CPU','LAB_ENGINE_LOAD','LAB_SAMPLE_KIND','LAB_MAINTENANCE','LAB_PRESENT_PATH')and
             isinstance(val,str)and 0<len(val)<=48,'unregistered instrument')
        x[k]=val
    return x
def condition(case,width=1,build='financial14',workers=1,memory='current',cores='os',depth=1,extra=None):
    must(case in ('hero','tree','combat','mirror')and 1<=width<=6 and workers in (0,1,2,4,8)and
         cores in ('os','group','pair')and memory in MODES and depth in (1,2),'screen range')
    return dict(case=case,frames=donor(case)['frames'],slots=width,build=slug(build),threads=workers,
          setting=memory,placement=cores,depth=depth,flags=knobs(build,extra or {}))
def cross(a,b):return [a,b,b,a]
def signature(r):
    return {k:v for k,v in r.items()if k not in ('slots','label')}
def solution(peak):
    size=64*math.ceil((peak*1.20+128)/64)
    must(0<peak and size>=peak+192 and size<Guard().instance,'classified bound')
    return dataclasses.replace(Guard(),instance=size,ceiling=size-96)
def budget_for(s,r):
    if not s['envelopes']:return Guard()
    e=envroot('SKUL_EVIDENCE');ident=signature(r)
    cert=next((v for v in s['envelopes']if ident==v['signature']),None)
    must(cert and cert['engine']==s['engine']and cert['program']==s['binaries'][r['build']]and
         cert['donor']==s['tapes'][r['case']]and cert['method']==s['methods']['engine_bench.py'],'class boundary')
    for name,value in cert['files'].items():must(sha(e/'核验'/(slug(name)+'.json'))==value,'bound source drift')
    must(len(cert['samples'])>=4 and sum(z['slots']for z in cert['samples'])>=4,'class support')
    g=solution(max(z['peak']for z in cert['samples']))
    must(dataclasses.asdict(g)==cert['guard'],'bound drift')
    return g
def register(tag,units,until,description,previous=(),envelopes=()):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    must(1<=len(units)<=120 and time.time()<until<=time.time()+86400,'bounded')
    profiles={k:donor(k)for k in {t['case']for t in units}}
    schedule=[dict(q,label=slug(f"{tag}_{i:02d}_w{q['slots']}"))for i,q in enumerate(units)]
    must(not any((e/'实验'/q['label']).exists()for q in schedule),'already attempted')
    versions={};manifests={}
    for k in {z['build']for z in schedule}:
        b=d/'builds'/slug(k);m=read(b/'manifest.json')
        must(m['controller']==sha(e/'基准/controller.json')and m['dll']==sha(b/'bin/SkulGym.dll')and
           all(sha(b/'src'/name)==h for name,h in m['sources'].items()),'build identity')
        if k=='candidate01':must(m['dll']==read(e/'work/layerbase01.json')['versions'][k],'original meter')
        elif k=='financial14':must(m['dll']==read(e/'核验/rebuild14.json')['comparison']['second'],'recent meter')
        else:
            proof=read(b/'engine-only.json')
            must(proof['program']==m['dll']and proof['reference']==read(e/'核验/rebuild14.json')['comparison']['second']and
              proof['game']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'new engine overlay')
        versions[k]=m['dll'];manifests[k]=sha(b/'manifest.json')
    req=max(r['slots']for r in schedule)
    v=dict(created=stamp(),until=until,study=slug(tag),purpose=description,source=sha(e/'work/layerbase01.json'),
       engine=sha(d/'content/UnityPlayer.dll'),runtime=sha(d/'content/MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll'),
       previous={k:sha(e/'核验'/(slug(k)+'.json'))for k in previous},design=sha(e/'基准/design02.json'),
       controller=sha(e/'基准/controller.json'),binaries=versions,manifests=manifests,tapes=profiles,schedule=schedule,
       topology=layout(),methods=methods(),envelopes=list(envelopes),
       copies={str(i):sha(d/'instances'/str(i)/'prepared.json')for i in range(1,req+1)})
    for z in schedule:budget_for(v,z)
    save(e/'work'/(slug(tag)+'.json'),v);print('REGISTERED',tag,len(units),sum(z['slots']for z in units),req)
def tape(s,r):
    return envroot('SKUL_EVIDENCE')/'实验'/s['tapes'][r['case']]['name']/'slot01/actions.bin'
def command(s,r):
    o=argparse.Namespace(label=r['label'],case=r['case'],build=r['build'],threads=r['threads'],slots=r['slots'],frames=r['frames'],
       batch=960,repeats=1,mode='engine',tape=str(tape(s,r)),timeout=900,panel=None,emit=False,envelope=None,extra=r['flags'])
    validate_options(o)
    return o
def vacancy(s,r):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');w=envroot('SKUL_REGISTER')
    must(all(not(p/'STOP').exists()for p in (e,d,w))and sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'other task')
    must(not any((p.info['name']or'').lower()=='skul.exe'for p in psutil.process_iter(['name'])),'user or other game')
    must(not(e/'实验'/r['label']).exists()and time.time()<s['until'],'spent allocation')
    must(s['controller']==sha(e/'基准/controller.json')and s['design']==sha(e/'基准/design02.json')and
         methods()==s['methods']and s['topology']==layout()and s['source']==sha(e/'work/layerbase01.json'),'driver or source drift')
    must(s['tapes'][r['case']]==donor(r['case'])and r['frames']==s['tapes'][r['case']]['frames'],'input or duration')
    must(sha(d/'content/UnityPlayer.dll')==s['engine']and sha(d/'content/MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll')==s['runtime'],'engine')
    root=d/'builds'/r['build']
    must(s['binaries'][r['build']]==sha(root/'bin/SkulGym.dll')and s['manifests'][r['build']]==sha(root/'manifest.json'),'code')
    must(all(sha(e/'核验'/(key+'.json'))==h for key,h in s['previous'].items()),'prior results')
    for i in range(1,r['slots']+1):
        f=d/'instances'/str(i);must(sha(f/'prepared.json')==s['copies'][str(i)]and not list((f/'Skul/BepInEx/plugins').iterdir()),'empty replica')
def screen(s,r):
    from capacity import survey
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');g=budget_for(s,r)
    allocation=needed_disk(r['frames'],960,1,1)
    extra=512 if r['case']in ('tree','hero')else 1408
    samples=[];base=None;streak=0
    for i in range(8):
        vacancy(s,r);rows=[q['facts']for q in survey(d,e,8,.35,g)['readings']]
        if base is None:base=rows[0]['page_total']
        checks=[allowance(g,x,[],r['slots'],extra,allocation,e.drive[0])for x in rows]
        v=[x['available']for x in rows];stable=max(v)-min(v)<=384
        intact=all(q['page_total']==base for q in rows)
        valid=stable and intact and not any(x['causes']for x in checks)
        samples.append(dict(readings=rows,decision=checks,ok=valid))
        streak=streak+1 if valid else 0
        if streak>=2 or not intact:break
    return dict(opened=stamp(),permitted=streak==2,observations=samples,guard=dataclasses.asdict(g),
           page=base,disk=allocation,supplement=extra)
def sources(name,i):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    return e,p,s,s['schedule'][i],p.parent/(name+'-receipts')
def run_one(name,i):
    e,p,s,r,book=sources(name,i);vacancy(s,r)
    gc={k:os.environ[k]for k in ENV_KEYS if k in os.environ};must(gc==MODES[r['setting']],'collector treatment')
    intake=book/(r['label']+'.entry.json');v=read(intake)
    must(v['permitted']and v['hash']==sha(p)and v['index']==i,'admission')
    o=command(s,r);n=r['slots'];g=budget_for(s,r);h=Pool(r['label'],n,g)
    h.until=s['until'];h.disk_forecast=v['disk'];h.extra=v['supplement']
    h.launching=TitleGate(h,r['depth'],1.25 if r['depth']==2 else 0.)
    try:
        opts=vars(o).copy();opts['tape']=dict(sha=sha(Path(o.tape)),bytes=Path(o.tape).stat().st_size)
        save(h.out/'manifest.json',dict(start=stamp(),options=opts,case=h.spec['cases'][r['case']],driver=sha(here/'engine_run.py'),
            protocol=sha(p),wrapper=sha(Path(__file__)),gc=gc,placement=r['placement'],intake=sha(intake)))
        h.open();must(h.base_page==v['page'],'page drift')
        join=threading.Barrier(n)if n>1 else None
        with concurrent.futures.ThreadPoolExecutor(max_workers=n)as pool:
            tasks=[pool.submit(client_run,h,k,o,Placement(h,k,r,s,join))for k in range(1,n+1)]
            groups=[item.result()for item in tasks]
        x=[q['records'][0]for q in groups]
        seconds=max(q['monotone_end']for q in x)-min(q['monotone_begin']for q in x)
        frames=sum(q['frames']for q in x)
        save(h.out/'timing.json',dict(records=groups,interval=seconds,frames=frames,rate=frames/seconds,realtime=frames/60/seconds,at=stamp()))
    finally:
        h.close()
        save(h.out/'launch-window.json',dict(depth=h.launching.depth,gap=h.launching.gap,code=sha(here/'staggered_boot.py'),entries=h.launching.history))
    must(not h.halted.is_set(),'resource interruption')
    print('CLOSED',r['label'],frames)
def examine(name,i):
    e,p,s,r,book=sources(name,i);k=r['label'];folder=e/'实验'/k
    entry=book/(k+'.entry.json');v=read(entry);rec=read(book/(k+'.json'))
    must(rec['code']==0 and rec['study']==sha(p)==v['hash']and len(rec['receipts'])==5 and all(sha(folder/key)==h for key,h in rec['receipts'].items()),'receipt')
    m=read(folder/'manifest.json');o=command(s,r);cfg=vars(o).copy()
    cfg['tape']=dict(sha=sha(Path(o.tape)),bytes=Path(o.tape).stat().st_size)
    must(cfg==m['options']and m['intake']==sha(entry)and m['protocol']==sha(p)and m['wrapper']==sha(Path(__file__))and
         m['gc']==MODES[r['setting']]and m['case']==read(e/'基准/design02.json')['cases'][r['case']]and
         cfg['tape']['sha']==s['tapes'][r['case']]['tape'],'experiment')
    g=budget_for(s,r);n=r['slots'];page=v['page'];pre=read(folder/'preflight.json')
    must(v['permitted']and v['guard']==dataclasses.asdict(g)==pre['guard']and v['index']==i and
         pre['slots_requested']==n and pre['facts']['page_total']==page and not pre['denied']and
         v['disk']==needed_disk(r['frames'],960,1,1)and v['supplement']==(512 if r['case']in ('hero','tree')else 1408),'guard')
    for w in v['observations'][-2:]:
        q=[allowance(g,a,[],n,v['supplement'],v['disk'],e.drive[0])for a in w['readings']]
        a=[t['available']for t in w['readings']]
        must(len(q)==8 and max(a)-min(a)<=384 and q==w['decision']and not any(t['causes']for t in q)and
             all(t['page_total']==page for t in w['readings']),'stable preflight')
    mock=argparse.Namespace(guard=g,capacity=n,extra=v['supplement'],disk_forecast=v['disk'],e=e,base_page=page)
    log=read(folder/'launch-window.json')
    boot=replay_window(log,n,dict(cap=r['depth'],gap=1.25 if r['depth']==2 else 0.,code=sha(here/'staggered_boot.py')))
    previous=[]
    for j in range(1,n+1):
        path=folder/('slot%02d'%j);a=read(path/'admission.json');q=read(path/'placement.json')
        must(a['slot']==j and sorted(q['actual'])==cpus(s['topology'],r['placement'],j),'placement')
        verify(a['paired'],g,lambda t,other:Pool.condition(mock,t,other))
        must(a['paired']['legacy']==Pool.condition(mock,a['sample'],a['peers'])and
             len(a['peers'])==len(a['paired']['attempts'][-1]['peers']),'candidate count')
        previous.append(len(a['peers']))
    must(sorted(previous)==list(range(n)),'cohort')
    a,views=inspect_one(folder,tape(s,r),s['binaries'][r['build']],r['threads'],r['frames'])
    must(len(views)==n and a['peak']<g.ceiling and not a['alarms']and not a['page_growth'],'power or pressure')
    anchors={c:'layerbase01_%02d_engine'%i for i,c in enumerate(('combat','tree','mirror','hero'))}
    anchors.update(tree='raw_worker26_05_tree',hero='raw_worker26_00_hero')
    ref=Trace(e/'实验'/anchors[r['case']]/'slot01')
    pairs=[projection(ref,t)for t in views]
    for v0,t in zip(pairs,views):
        if t.num<ref.num:
            v0['overlap_only']=True
    return dict(code=sha(Path(__file__)),plan=sha(p),command=r,setup=boot,launch_s=rec['elapsed'],results=a,
           receipts=sha(book/(k+'.json')),reference=sha(ref.slot/'meter-000.f64'),against_reference=pairs)
def execute(name):
    e,p,s,_,book=sources(name,0);book.mkdir()
    for i,r in enumerate(s['schedule']):
        k=r['label'];admit=screen(s,r);save(book/(k+'.entry.json'),dict(admit,hash=sha(p),index=i))
        if not admit['permitted']:
            print('HELD',i,k,admit['observations'][-1]['decision'][-1],flush=True);return
        print('START',i,k,stamp(),flush=True)
        env={a:b for a,b in os.environ.items()if a not in ENV_KEYS};env.update(MODES[r['setting']])
        start=time.perf_counter()
        z=subprocess.run([sys.executable,'-B','-u',str(Path(__file__)),'child',name,str(i)],cwd=here,env=env,creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True)
        elapsed=time.perf_counter()-start;h=e/'实验'/k;(book/(k+'.out')).write_bytes(z.stdout+z.stderr)
        save(book/(k+'.json'),dict(code=z.returncode,study=sha(p),elapsed=elapsed,at=stamp(),
             receipts={v:sha(h/v)for v in ('timing.json','manifest.json','preflight.json','safety.json','launch-window.json')if(h/v).is_file()}))
        if z.returncode:
            print('INCOMPLETE',k,(z.stdout+z.stderr)[-520:].decode(errors='replace'),flush=True);return
        a=examine(name,i);save(book/(k+'.verified.json'),a)
        w=a['results']
        print('PASS',i,k,w['inputs'],round(w['rate'],2),round(w['peak'],1),[u['projected_changes'] for u in a['against_reference']],flush=True)
    print('PASS COMPLETE',name,len(s['schedule']),stamp(),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='child':run_one(sys.argv[2],int(sys.argv[3]))
    else:execute(sys.argv[1])
