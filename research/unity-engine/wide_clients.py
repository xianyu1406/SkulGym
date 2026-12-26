"""Serialized engine starts, staggered high-water reserves for one qualified profile."""
from wide_budget import *
from intake_alignment import verify
from evidence import readrows

def gate(s,r):
    e=envroot('SKUL_EVIDENCE');q=r['forecast'];file=e/'核验'/(slug(q['key'])+'.json');v=read(file)
    must(q['code']==sha(Path(__file__)) and sha(file)==s['previous'][q['key']]and v['source']==sha(here/'wide_budget.py'),'envelope identity')
    base={k:t for k,t in r.items()if k!='forecast'}
    must(1<=r['slots']<=8 and v['signature']==signature(base)and s['binaries'][r['build']]==v['program']and
         r['depth']==1 and r['case']in ('hero','tree')and r['placement']=='os','workload')
    must(all(sha(e/'核验'/(key+'_report.json'))==h for key,h in v['prior'].items()),'training inputs for forecast')
    a=v['samples'];expect=numbers(max(x['peak']for x in a),max(x['at_title']for x in a),max(x['after_ready']for x in a),len(v['blocks']),len(a))
    must(expect==v['turnover'],'derived bound')
    return Guard(**expect['guard']),expect['extra'],expect['ready_ceiling']
def schedule(tag,widths,certificate,until,parents):
    e=envroot('SKUL_EVIDENCE');v=read(e/'核验'/(slug(certificate)+'.json'))
    must(all(type(q)is int and 1<=q<=8 for q in widths)and 0<len(widths)<=32,'allocator range')
    profiles=[]
    seen=set()
    for src in parents:
        p=e/'核验'/(slug(src)+'.json');before=read(p)
        must(before['approved_for_comparison'],'unconfirmed prior job')
        for row in before['groups']:
            if row['signature']==v['signature']and row['comparable']:seen.add(row['slots'])
    for n in widths:
        if n>6:must(n-1 in seen,'preceding width not verified')
        profiles.append(dict(v['signature'],slots=n,forecast=dict(key=certificate,code=sha(Path(__file__)))))
    register(tag,profiles,until,'Phase-aware deterministic input only. No neural or agent work, no shorter suffix, no concurrent cold boots. Cold start extras are credited once, all resource floors unchanged, retirement earlier.',previous=['lanes78_26',certificate,*parents])
class Staged(Pool):
    def protect(self):
        super().protect()
        with self.mutex:
            for child,p in self.live.values():
                if child.poll()is not None:continue
                try:peak=p.memory_info().peak_pagefile/M
                except psutil.NoSuchProcess:continue
                if peak>=self.guard.ceiling:
                    self.halt('private watermark at early retirement')
                    raise RuntimeError('staged forecast exceeded')
    def admit(self,slot):
        with self.mutex:
            for n,(child,p)in self.live.items():
                h=self.out/('slot%02d'%n)/'ready.json'
                must(child.poll()is None and h.exists()and self.phase[n]=='boot','serial title arrival')
                v=read(h)
                must(v['pid']==p.pid and v['isolated']and v['at_ready']['private']<=self.ready_high and
                     p.memory_info().private<=self.ready_high*M,'post-ready envelope')
        return super().admit(slot)
class StageCheck(Placement):
    def wait(self,timeout):
        path=self.h.out/('slot%02d'%self.i)/'ready.json'
        v=read(path)
        must(v['isolated']and v['at_ready']['private']<=self.h.ready_high,'title admission')
        with self.h.mutex:
            _,p=self.h.live[self.i]
            must(p.pid==v['pid']and p.memory_info().private<=self.h.ready_high*M,'live title guard')
        return super().wait(timeout)

def prescreen(s,r):
    from capacity import survey
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    g,extra,maxready=gate(s,r);disk=needed_disk(r['frames'],960,1,1)
    windows=[];stable=0;page=None
    for step in range(9):
        vacancy(s,r)
        readings=[z['facts']for z in survey(d,e,8,.35,g)['readings']]
        if page is None:page=readings[0]['page_total']
        changes=any(q['page_total']!=page for q in readings)
        tests=[allowance(g,x,[],r['slots'],extra,disk,e.drive[0])for x in readings]
        values=[x['available']for x in readings]
        ok=not changes and not any(v['causes']for v in tests)and max(values)-min(values)<=384
        windows.append(dict(samples=readings,tests=tests,ok=ok))
        stable=stable+1 if ok else 0
        if stable>=2 or changes:break
    return dict(allowed=stable==2,windows=windows,page=page,disk=disk,at=stamp(),guard=dataclasses.asdict(g),extra=extra,title=maxready)
def worker(name,i):
    e,p,s,r,book=sources(name,i);vacancy(s,r)
    g,extra,maxready=gate(s,r);ck=book/(r['label']+'.entry.json');screen=read(ck)
    must(screen['allowed']and screen['protocol']==sha(p)and screen['guard']==dataclasses.asdict(g)and
         screen['extra']==extra and screen['title']==maxready and {k:os.environ[k]for k in ENV_KEYS if k in os.environ}==MODES[r['setting']],'admission')
    o=command(s,r);h=Staged(r['label'],r['slots'],g);h.extra=extra
    h.until=s['until'];h.disk_forecast=screen['disk'];h.ready_high=maxready
    h.launching=TitleGate(h,1,0.)
    try:
        spec=vars(o).copy();spec['tape']=dict(sha=sha(Path(o.tape)),bytes=Path(o.tape).stat().st_size)
        save(h.out/'manifest.json',dict(start=stamp(),options=spec,case=h.spec['cases'][o.case],driver=sha(here/'engine_run.py'),
            protocol=sha(p),wrapper=sha(Path(__file__)),gc=MODES[r['setting']],placement=r['placement'],intake=sha(ck)))
        h.open();must(h.base_page==screen['page'],'page')
        joint=threading.Barrier(o.slots)if o.slots>1 else None
        with concurrent.futures.ThreadPoolExecutor(max_workers=o.slots)as pool:
            fs=[pool.submit(client_run,h,a,o,StageCheck(h,a,r,s,joint))for a in range(1,o.slots+1)]
            groups=[item.result()for item in fs]
        segments=[row['records'][0]for row in groups];n=sum(v['frames']for v in segments)
        dt=max(v['monotone_end']for v in segments)-min(v['monotone_begin']for v in segments)
        save(h.out/'timing.json',dict(records=groups,interval=dt,frames=n,rate=n/dt,realtime=n/dt/60,at=stamp()))
    finally:
        h.close()
        save(h.out/'launch-window.json',dict(depth=1,gap=0.,entries=h.launching.history,code=sha(here/'staggered_boot.py')))
    must(not h.halted.is_set(),'watcher')
def examine_wide(tag,i):
    e,p,s,r,book=sources(tag,i);k=r['label'];h=e/'实验'/k;g,extra,maxready=gate(s,r)
    ck=book/(k+'.entry.json');v=read(ck);z=read(book/(k+'.json'));m=read(h/'manifest.json')
    n=r['slots'];pre=read(h/'preflight.json')
    opt=vars(command(s,r));opt['tape']=dict(sha=sha(tape(s,r)),bytes=tape(s,r).stat().st_size)
    must(z['study']==m['protocol']==v['protocol']==sha(p)and not z['code']and m['wrapper']==sha(Path(__file__))and
       len(z['files'])==5 and all(sha(h/f)==value for f,value in z['files'].items())and
       m['options']==opt and m['intake']==sha(ck)and m['case']==read(e/'基准/design02.json')['cases'][r['case']]and
       m['gc']==MODES[r['setting']]and m['placement']=='os','closed configuration')
    must(v['allowed']and v['guard']==pre['guard']==dataclasses.asdict(g)and len(v['windows'])>=2 and
        v['disk']==needed_disk(r['frames'],960,1,1)and v['title']==maxready and v['extra']==extra and
        pre['facts']['page_total']==v['page']and not pre['denied'],'host')
    for win in v['windows'][-2:]:
        a=[allowance(g,x,[],n,extra,v['disk'],e.drive[0])for x in win['samples']]
        values=[x['available']for x in win['samples']]
        must(win['ok']and len(a)==8 and a==win['tests']and max(values)-min(values)<=384 and
             all(x['page_total']==v['page']for x in win['samples'])and not any(x['causes']for x in a),'reserve proof')
    mock=argparse.Namespace(guard=g,capacity=n,extra=extra,disk_forecast=v['disk'],e=e,base_page=v['page'])
    previous=[];ready=[];anchor=Trace(e/'实验'/('raw_worker26_05_tree'if r['case']=='tree'else'raw_worker26_00_hero')/'slot01')
    for j in range(1,n+1):
        slot=h/('slot%02d'%j);b=read(slot/'ready.json');a=read(slot/'admission.json')
        verify(a['paired'],g,lambda t,other:Pool.condition(mock,t,other));previous.append(len(a['peers']))
        must(a['paired']['legacy']==Pool.condition(mock,a['sample'],a['peers'])and a['slot']==j and b['isolated']and
           b['at_ready']['private']<=maxready and a['dll']==s['binaries'][r['build']]and
           sorted(read(slot/'placement.json')['actual'])==s['topology']['allowed'],'slot proof')
        ready.append(dict(slot=j,private=b['at_ready']['private'],entry=sha(slot/'admission.json'),arrival=sha(slot/'ready.json')))
    must(sorted(previous)==list(range(n)),'ordered admission')
    boot=replay_window(read(h/'launch-window.json'),n,dict(cap=1,gap=0.,code=sha(here/'staggered_boot.py')))
    m,views=inspect_one(h,tape(s,r),s['binaries'][r['build']],r['threads'],r['frames'])
    must(len(views)==n and m['peak']<g.ceiling and not m['alarms']and not m['page_growth'],'monitor findings')
    pairs=[projection(anchor,t)for t in views]
    return dict(results=m,ready=ready,reference=sha(anchor.slot/'meter-000.f64'),checks=pairs,launch=boot,elapsed=z['elapsed'],
                match=m['finished']and all(q['equivalent']for q in pairs))
def launch_wide(name):
    e,p,s,_,book=sources(name,0);book.mkdir()
    for i,r in enumerate(s['schedule']):
        k=r['label'];v=prescreen(s,r)
        save(book/(k+'.entry.json'),dict(v,protocol=sha(p),index=i))
        if not v['allowed']:print('HELD',i,k,v['windows'][-1]['tests'][-1],flush=True);return
        print('START',i,k,stamp(),flush=True)
        env={a:b for a,b in os.environ.items()if a not in ENV_KEYS};env.update(MODES[r['setting']]);beg=time.perf_counter()
        run=subprocess.run([sys.executable,'-B','-u',str(Path(__file__)),'child',name,str(i)],cwd=here,env=env,
                 capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        h=e/'实验'/k;elapsed=time.perf_counter()-beg
        (book/(k+'.out')).write_bytes(run.stdout+run.stderr)
        save(book/(k+'.json'),dict(study=sha(p),at=stamp(),code=run.returncode,elapsed=elapsed,
             files={v:sha(h/v)for v in ('timing.json','manifest.json','preflight.json','safety.json','launch-window.json')if(h/v).is_file()}))
        if run.returncode:
            print('INCOMPLETE',i,k,(run.stdout+run.stderr)[-560:].decode(errors='replace'));return
        proof=examine_wide(name,i);save(book/(k+'.verified.json'),proof);v=proof['results']
        print('PASS',i,k,v['inputs'],round(v['rate'],2),round(v['peak']),proof['match'],flush=True)
        if not proof['match']:print('WITHHELD',i,k,flush=True);return
    print('PASS COMPLETE',name,len(s['schedule']),stamp())
def review_wide(name):
    e,p,s,_,book=sources(name,0);groups=[];runs=[];values=defaultdict(list)
    for i,r in enumerate(s['schedule']):
        k=r['label'];file=book/(k+'.verified.json');q=examine_wide(name,i)
        must(json.loads(json.dumps(q))==read(file),'independent replay')
        v=q['results'];ident=signature(r);ident.pop('forecast')
        values[r['slots']].append(v)
        runs.append(dict(label=k,profile=r['case'],signature=ident,width=r['slots'],sha=sha(file),match=q['match'],
                       measurements=v,ready=q['ready'],setup=q['launch'],dispatch=q['elapsed']))
    for width,rows in values.items():
        v=metrics(rows);valid=all(t['match']for t in runs if t['width']==width)
        groups.append(dict(signature=ident,slots=width,metrics=v,comparable=valid))
        print('WIDTH',width,valid,v)
    save(e/'核验'/(name+'_report.json'),dict(method=sha(Path(__file__)),protocol=sha(p),approved_for_comparison=all(v['match']for v in runs),groups=groups,runs=runs))
if __name__=='__main__':
    if sys.argv[1]=='child':worker(sys.argv[2],int(sys.argv[3]))
    elif sys.argv[1]=='check':review_wide(sys.argv[2])
    else:launch_wide(sys.argv[1])
