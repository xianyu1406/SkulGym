"""Bounded cold cohorts. Isolated application state, fixed allocation, no resident worker.
Every admission, including successor launches, reserves live plus unstarted capacity.
"""
from engine_run import *
from width_trials import job,params,decision,steady
from capacity import needed_disk

KINDS=('group','immediate','independent')
LANES=2
WAVES=3
def physical(ticket):
    must(type(ticket)is int and 1<=ticket<=LANES*WAVES,'ticket')
    return (ticket-1)%LANES+1
def dispatch(phase):
    must(phase in ('fixed','auto'),'phase')
    a=KINDS if phase=='fixed'else (KINDS[2],KINDS[0],KINDS[1])
    return a+a[::-1]
def active_limits(s,peers,g,base,extra,drive,cost):
    must(0<=len(peers)<LANES and all(math.isfinite(v)and v>=0 for v in peers),'unobserved peer')
    remaining=list(peers)+[0]*(LANES-len(peers)-1)
    causes=set(g.reasons(s,remaining,True,base))
    need=g.instance+sum(max(0,g.instance-v)for v in remaining)
    capacity=s['available']-max(g.commit,math.ceil(.09*s['limit']))-need
    room=s['free']-g.ram-need
    if min(capacity,room)<extra:causes.add('reserve swing')
    if s['gpu_free']<g.gpu+g.device_start*LANES:causes.add('vram')
    if s['storage'].get(drive,0)<g.data_disk+cost*LANES:causes.add('future logs')
    if s['cpu']>55:causes.add('busy')
    if s['page_total']!=base:causes.add('paging')
    return dict(held=len(peers),reserve=need,commit=capacity,physical=room,reasons=sorted(causes))
def clear_identity(keys):
    slots=[physical(i)for i in keys]
    return len(set(slots))==len(slots)<=LANES

class QueueController(Controller):
    def inspect_lane(self,slot,distinct=False):
        with self.mutex:
            must(not distinct and clear_identity([*self.live,slot]),'physical lane in use')
        return super().inspect_lane(physical(slot),False)
    def protect(self):
        super().protect()
        must(time.time()<self.until,'study end')
    def condition(self,s,ps):
        return active_limits(s,ps,self.guard,self.base_page,self.extra,self.e.drive[:1],self.disk_forecast)
    def admit(self,slot):
        self.protect()
        with self.mutex:must(clear_identity([*self.live,slot]),'overlapping launches')
        r=super().admit(slot)
        from intake_alignment import screen
        qualification=screen(self,r)
        if qualification['status']!='admitted':
            save(self.out/('denied-'+uuid.uuid4().hex[:12]+'.json'),dict(at=stamp(),slot=slot,sample=r['sample'],peers=r['peers'],why=qualification['reasons'],evidence=qualification))
            raise RuntimeError('additional headroom check')
        self.protect()
        must(not self.unrelated(),'other client appeared during wait')
        final=qualification['attempts'][-1]
        r.update(physical_lane=physical(slot),full_reserve=final['bounds'],paired=qualification)
        return r
    def next_window(self,ticket):
        # No game in the assigned lane until 16 stable observations pass.
        records=[];consecutive=0;blocked=False
        meter=ResourceMeter([self.d,self.e])
        try:
            for _ in range(10):
                part=[]
                for j in range(8):
                    time.sleep(.35);self.protect()
                    with self.mutex:
                        must(clear_identity([*self.live,ticket]),'occupied')
                        s=meter.sample(True);peers=self.reservations()
                    ref=self.condition(s,peers)
                    part.append(dict(facts=s,peers=peers,bounds=ref))
                    if s['page_total']!=self.base_page:blocked=True;break
                origin=[x['facts']['available']for x in part]
                spread=max(origin)-min(origin)
                okay=not blocked and spread<=384 and all(not x['bounds']['reasons']for x in part)
                consecutive=consecutive+1 if okay else 0
                records.append(dict(ok=okay,spread=spread,rows=part))
                if blocked or consecutive>=2:break
        finally:meter.close()
        save(self.out/('next-%02d.json'%ticket),dict(ticket=ticket,when=stamp(),windows=records,accepted=consecutive==2))
        must(consecutive==2,'stable successor intake')

def synchronize(mode,lane,client,title,wave,check,stop):
    """Each physical resource receives an equal number of tickets even after a death."""
    must(mode in KINDS and lane in range(1,LANES+1),'allocation')
    output=[]
    try:
        for i in range(WAVES):
            ticket=i*LANES+lane
            if i:
                if mode!='independent':wave.wait(timeout=180)
                check(ticket)
            output.append(client(ticket,title if mode=='group'else None))
    except BaseException:
        stop()
        title.abort();wave.abort()
        raise
    return output
def versions():
    return {k:sha(here/k)for k in ('rolling_lab.py','rolling_review.py','intake_alignment.py','intake_evidence.py','engine_run.py','resources.py','capacity.py','early_warning.py',
        'envelope.py','width_trials.py','fidelity.py','scaling_witness.py','evidence.py','time_review.py','decision_pass.py','session_health.py',
        'cohort_contract.py','contact_review.py','split_review.py','key_review.py','confirmation_review.py','journal_trial.py')}
def planning(name,base,phase,prior,until,withheld,identity):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    p=e/'work'/(slug(name)+'.json')
    tag=slug(base);v=d/'builds'/tag/'bin/SkulGym.dll'
    f=e/'核验'/(slug(prior)+'.json');proof=read(f)
    must(not p.exists() and time.time()<until<=time.time()+86400,'new and finite')
    must(sha(v)==proof['program']==read(e/'核验/rebuild14.json')['comparison']['second'],'registered build')
    if phase=='fixed':must(proof['phase']=='fixed'and proof['allowed']>=LANES and all(r['aligned']for r in proof['pairs']),'prior state and slots')
    else:must(proof['phase']=='fixed'and proof['qualified']and proof['methods']==versions(),'cold comparison')
    ref=e/'实验/steady_fixed26_00_w1/slot01'
    tape=e/'实验/tree01/slot01/actions.bin'
    from intake_evidence import certified_empty
    event=e/'核验'/(slug(identity)+'.json')
    must(certified_empty(e,withheld)==read(event)['interruption']and sha(here/'intake_evidence.py')==read(event)['program'],'previously zero controls')
    earlier=read(e/'work'/(slug(withheld)+'.json'))
    must(earlier['phase']=='auto'and earlier['until']==until and earlier['program']==sha(v),'same pending assignment')
    choices=dispatch(phase);assignments=[]
    for i,variant in enumerate(choices):
        key=slug(f'{name}_{i:02d}')
        must(not(e/'实验'/key).exists(),'used name')
        stage,n=('tree',6000)if phase=='fixed'else ('mirror',38400)
        command=job(key,stage,n,LANES,base,phase)
        if phase=='auto':must(command[1:]==earlier['assignments'][i]['args'][1:]and variant==earlier['assignments'][i]['variant'],'no changes to game, schedule or controls')
        assignments.append(dict(key=key,variant=variant,args=command))
    save(p,dict(issued=stamp(),until=until,program=sha(v),base=tag,phase=phase,inventory=sha(e/'基准/design02.json'),
        timing_method='bracket peer samples and require two consecutive passes',earlier=sha(ref/'meter-000.f64'),
        observed_interruption=sha(event),prior_allocation=sha(e/'work'/(withheld+'.json')),
        methods=versions(),assignments=assignments,width=LANES,rounds=WAVES,prior=prior,study=sha(f),input=sha(tape),
        commission={i:sha(d/'instances'/str(i)/'prepared.json')for i in range(1,LANES+1)},
        criteria='Same treatment order reversed, 3 cold clients per physical lane. Primary rate is usable combat observations divided by elapsed time including admission, startup, handoffs and shutdown. Full fixed-input comparison against same single-client trajectory is required before autonomous measurements. Session branch only.'))
    print('FROZEN ROTATION',name,choices)
def options_for(entry,s,e):
    a=entry['args'];n=int(a[a.index('--frames')+1]);fixed=s['phase']=='fixed'
    must(a==job(entry['key'],'tree'if fixed else'mirror',6000 if fixed else 38400,LANES,s['base'],s['phase']),'frozen command')
    tape=e/'实验/tree01/slot01/actions.bin'if fixed else None
    o=argparse.Namespace(label=entry['key'],case='tree'if fixed else'mirror',mode='full'if fixed else'auto',
        frames=n,slots=LANES,threads=1,repeats=1,batch=960,extra=params(s['phase']),timeout=2100,build=s['base'],
        emit=False,panel=None,envelope=None,tape=str(tape)if tape else None)
    validate_options(o)
    return o
def preflight(e,d,s,o):
    for root in (d,e,envroot('SKUL_REGISTER')):must(not(root/'STOP').exists(),'stopped')
    must(sha(envroot('SKUL_REGISTER')/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'formal pause')
    must(time.time()<s['until']and versions()==s['methods']and not(e/'实验'/o.label).exists(),'conditions')
    must(sha(e/'基准/design02.json')==s['inventory']and sha(e/'核验'/(slug(s['prior'])+'.json'))==s['study'],'origin')
    must(not any((q.info['name']or'').lower()=='skul.exe' for q in psutil.process_iter(['name'])),'existing client')
    must(sha(d/'builds'/o.build/'bin/SkulGym.dll')==s['program']and sha(e/'实验/tree01/slot01/actions.bin')==s['input'],'program or controls')
    for k,v in s['commission'].items():
        folder=d/'instances'/str(int(k))
        must(sha(folder/'prepared.json')==v and not list((folder/'Skul/BepInEx/plugins').iterdir()),'occupied')
def run_trial(name,i):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    p=e/'work'/(slug(name)+'.json');s=read(p);entry=s['assignments'][i]
    must(s['rounds']==WAVES and s['width']==LANES and entry['variant']==dispatch(s['phase'])[i],'queue')
    opt=options_for(entry,s,e);extra=512 if opt.mode=='full'else 1408
    t0=time.perf_counter()
    initial=steady(lambda:preflight(e,d,s,opt),lambda:decision(d,e,LANES,extra,opt.frames*WAVES),12,2)
    record=e/'work'/(name+'-receipts')/(opt.label+'.intake.json')
    save(record,dict(slot=i,entry=entry,plan=sha(p),sample=initial,when=stamp()))
    must(initial['qualified'],'no qualified start')
    h=QueueController(opt.label,LANES);h.until=s['until'];h.extra=extra
    h.disk_forecast=needed_disk(opt.frames,960,1,1)*WAVES
    try:
        cfg=vars(opt).copy()
        if opt.tape:cfg['tape']=dict(bytes=Path(opt.tape).stat().st_size,sha=sha(Path(opt.tape)))
        save(h.out/'manifest.json',dict(start=stamp(),options=cfg,case=h.spec['cases'][opt.case],driver=sha(here/'engine_run.py'),
             queue=sha(Path(__file__)),rounds=WAVES,variant=entry['variant'],intake=sha(record),study=sha(p)))
        h.open()
        must(h.base_page==initial['survey']['readings'][-1]['facts']['page_total'],'paging changed before admission')
        title=threading.Barrier(LANES);wave=threading.Barrier(LANES)
        def client(ticket,after_title):
            h.protect()
            result=client_run(h,ticket,opt,after_title)
            exit0=read(h.out/('slot%02d'%ticket)/'exit.json')
            must(exit0['exited']and exit0['removed']and exit0['profile_same']and not exit0['forced'],'ticket closure')
            return result
        with concurrent.futures.ThreadPoolExecutor(max_workers=LANES)as pool:
            jobs=[pool.submit(synchronize,entry['variant'],k,client,title,wave,h.next_window,
                    lambda:h.halt('stop cold queue'))for k in range(1,LANES+1)]
            rows=sorted([slot for f in jobs for slot in f.result()],key=lambda v:v['slot'])
        must([v['slot']for v in rows]==list(range(1,LANES*WAVES+1)),'allocation')
        parts=[u['records'][0]for u in rows]
        length=max(v['monotone_end']for v in parts)-min(v['monotone_begin']for v in parts)
        n=sum(v['frames']for v in parts)
        save(h.out/'timing.json',dict(records=rows,interval=length,frames=n,rate=n/length,realtime=n/(60*length),at=stamp(),
                 width=LANES,rounds=WAVES))
    finally:h.close()
    must(not h.halted.is_set(),'session halted')
    print('CLOSED',opt.label,n,time.perf_counter()-t0)
def launch(name):
    from rolling_review import verify
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    work=e/'work'/(name+'-receipts');work.mkdir()
    for i,a in enumerate(s['assignments']):
        k=slug(a['key']);must(time.time()<s['until'] and s['methods']==versions()and not(e/'实验'/k).exists(),'cannot start')
        print('START',i,k,stamp(),flush=True)
        begin=time.perf_counter();job0=subprocess.run([sys.executable,'-B','-u',str(here/'rolling_lab.py'),'one',name,str(i)],
               cwd=here,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW);elapsed=time.perf_counter()-begin
        root=e/'实验'/k
        (work/(k+'.out')).write_bytes(job0.stdout+job0.stderr)
        save(work/(k+'.json'),dict(exit=job0.returncode,seconds=elapsed,source=sha(p),when=stamp(),evidence={r:sha(root/r)for r in
             ('safety.json','timing.json','manifest.json','preflight.json')if(root/r).is_file()}))
        if job0.returncode:
            print('INCOMPLETE',k,(job0.stdout+job0.stderr)[-500:].decode(errors='replace'));return
        test=verify(p,s,i);save(work/(k+'.checked.json'),test)
        print('PASS',i,k,test['inputs'],round(elapsed,3),round(test['usable_hz'],1),test['issues'],flush=True)
        if test['issues']:print('WITHHELD',k,'review before more jobs');return
    print('PASS COMPLETE',name,len(s['assignments']),stamp(),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='one':run_trial(sys.argv[2],int(sys.argv[3]))
    else:launch(sys.argv[1])
