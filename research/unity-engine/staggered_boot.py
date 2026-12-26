"""Compare time spent starting a group without overlapping admissions.
Use a maximum of two unready titles and serial verification before every spawn.
Each bounded worker replaces only its own controller factory during startup.
"""
import real_capacity as client
from real_capacity import *
from real_capacity_review import inspect_run,collect

class TitleGate:
    def __init__(self,owner,depth,gap):
        must(depth in (1,2)and ((depth==1 and gap==0)or(depth==2 and 1.25<=gap<=4.0)),'startup limits')
        self.host=owner;self.depth=depth;self.gap=gap;self.lock=threading.Condition()
        self.history=[];self.unready=0;self.total=0
        self.turn=threading.local()
    def __enter__(self):
        with self.lock:
            h=self.host;deadline=time.monotonic()+125.
            while True:
                now=time.monotonic();must(now<deadline and not h.halted.is_set(),'launch cancelled')
                with h.mutex:live=h.entries
                must(live<=self.total,'unrecorded entry')
                if live==self.total and self.unready<self.depth:
                    if self.history:
                        when=self.history[-1].setdefault('seen_attached',now)
                        if when+self.gap>now and self.unready:
                            self.lock.wait(timeout=min(.065,when+self.gap-now));continue
                    self.total+=1;self.unready+=1
                    entry=dict(order=self.total,enter=now,earlier=live,unready=self.unready)
                    self.turn.entry=entry;self.history.append(entry)
                    return self
                self.lock.wait(timeout=.065)
    def __exit__(self,kind,err,trace):
        with self.lock:
            entry=self.turn.entry;entry['done']=time.monotonic();entry['completed']=kind is None
            with self.host.mutex:
                entry['attached_when_done']=self.host.entries
            self.unready-=1
            if kind is not None:self.host.halted.set()
            self.lock.notify_all()
        return False

def batch(key,until,previous,slots,certificate=None):
    must(2<=slots<=6,'comparison width')
    e=envroot('SKUL_EVIDENCE')
    for prior in previous:
        v=read(e/'核验'/(slug(prior)+'.json'));must(not v.get('problems'),'previous failure')
    order=(1,2,2,1)
    rows=[]
    for i,n in enumerate(order):
        r=unit(key+'_%02d_w%d'%(i,slots),'current','tree',6000,slots)
        r['start_group']=dict(cap=n,gap=1.25 if n==2 else 0.,code=sha(Path(__file__)))
        rows.append(r)
    form(key,'fixed controls, readiness pipeline crossover',rows,until,previous,certificate)
def replay_window(log,slots,config):
    must(log['depth']==config['cap']and log['gap']==config['gap']and
         len(log['entries'])==slots and log['code']==config['code'],'launch treatment')
    peak=0;prior=[];overlap=0.
    for i,x in enumerate(log['entries']):
        n=1+sum(t['done']>x['enter']for t in prior)
        must(x['completed']and x['done']>=x['enter']and x['order']==i+1 and x['earlier']==i and
             i+1<=x['attached_when_done']<=slots and x['unready']==n<=config['cap'],'concurrency proof')
        if i:
            p=prior[-1]
            must(p['enter']<=p['seen_attached']<=x['enter']and
                 (p['done']<=x['enter']or x['enter']-p['seen_attached']+1e-8>=config['gap']),'gated launch interval')
            overlap+=max(0,min(p['done'],x['done'])-x['enter'])
        prior.append(x);peak=max(peak,n)
    return dict(serialized_admission=True,depth=peak,measured_launch_s=max(x['done']for x in prior)-prior[0]['enter'],overlap_s=overlap)
def child(name,i):
    p=envroot('SKUL_EVIDENCE')/'work'/(slug(name)+'.json')
    s=read(p);r=s['schedule'][i];x=r['start_group']
    must(x['code']==sha(Path(__file__))and r['case']=='tree'and r['frames']==6000,'phase')
    # This is a fresh subprocess. The standard Game, watch loop, client
    # environment, full resource guards and RPC implementation stay intact.
    current=client.Pool
    class StagedPool(current):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.launching=TitleGate(self,x['cap'],x['gap'])
        def close(self):
            try:super().close()
            finally:
                save(self.out/'launch-window.json',dict(depth=x['cap'],gap=x['gap'],code=x['code'],entries=self.launching.history))
    try:
        client.Pool=StagedPool
        client.worker(name,i)
    finally:client.Pool=current
def validate(name,i):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p);r=s['schedule'][i];key=r['label']
    h=e/'实验'/key;file=h/'launch-window.json';timing=read(h/'timing.json')
    cert=replay_window(read(file),r['slots'],r['start_group'])
    admitted=sorted([read(h/('slot%02d'%k)/'admission.json')for k in range(1,r['slots']+1)],key=lambda v:v['at'])
    must([len(a['peers'])for a in admitted]==list(range(r['slots'])),'unaccounted peer')
    must(all(len(t['peers'])==i for i,a in enumerate(admitted)for t in a['paired']['attempts']if t['state']=='admitted'),'unmatched reservation')
    ready=max(read(h/('slot%02d'%k)/'ready.json')['total_ready']for k in range(1,r['slots']+1))
    must(abs(ready-cert['measured_launch_s'])<=.75 and timing['frames']==r['frames']*r['slots'],'startup endpoint')
    return dict(cert,window=sha(file),ready=ready)
def run_group(name):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    book=p.parent/(name+'-receipts');book.mkdir()
    for i,r in enumerate(s['schedule']):
        k=r['label'];x=r['start_group'];must(x['code']==sha(Path(__file__)),'runner identity')
        pre=prepare_one(r,s)
        save(book/(k+'.entry.json'),dict(pre,hash=sha(p),index=i))
        if not pre['permitted']:print('HELD',i,k,pre['windows'][-1]['tests'][-1],flush=True);return
        print('START',i,k,stamp(),flush=True)
        env={a:b for a,b in os.environ.items()if a not in ENV_KEYS};env.update(MODES[r['setting']])
        t=time.perf_counter()
        run=subprocess.run([sys.executable,'-B','-u',str(Path(__file__)),'one',name,str(i)],cwd=here,capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW,env=env)
        seconds=time.perf_counter()-t;h=e/'实验'/k
        (book/(k+'.out')).write_bytes(run.stdout+run.stderr)
        save(book/(k+'.json'),dict(code=run.returncode,study=sha(p),completed=stamp(),elapsed=seconds,
             receipts={v:sha(h/v)for v in ('timing.json','manifest.json','safety.json','preflight.json')if(h/v).exists()}))
        must(run.returncode==0,'retained launch failure '+k)
        verified=inspect_run(p,s,i)
        save(book/(k+'.verified.json'),verified)
        check=validate(name,i);save(book/(k+'.start.json'),check)
        print('PASS',i,k,verified['n'],round(verified['rate'],2),round(verified['peak']),verified['issues'],round(check['ready'],2),check['depth'],flush=True)
        if verified['issues']:print('WITHHELD',k,flush=True);return
    print('PASS COMPLETE',name,len(s['schedule']),stamp(),flush=True)
def audit(name):
    collect(name,name+'_report')
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    times={}
    for i,r in enumerate(s['schedule']):
        k=r['label'];book=p.parent/(name+'-receipts')
        v=read(book/(k+'.verified.json'));w=validate(name,i)
        must(read(book/(k+'.start.json'))==w and r['start_group']['code']==sha(Path(__file__))and not v['issues'],'evidence')
        y=times.setdefault(str(r['start_group']['cap']),[])
        y.append(dict(w,name=k,active=v['stats']['active'],inclusive=v['stats']['inclusive'],rate=v['rate'],cold=v['stats']['inclusive_hz'],
                 cpu=v['stats']['stats']['CPU_observed'],high=v['peak'],minima=v['stats']['stats']['minimum']))
    must([len(times[k])for k in ('1','2')]==[2,2],'incomplete rotation')
    summary={k:{field:statistics.fmean(x[field]for x in items)for field in ('active','inclusive','ready','rate','cold','cpu','overlap_s')}for k,items in times.items()}
    save(e/'核验'/(name+'_timing.json'),dict(study=sha(p),code=sha(Path(__file__)),trials=times,summary=summary))
    print('TIME',summary)
if __name__=='__main__':
    if sys.argv[1]=='one':child(sys.argv[2],int(sys.argv[3]))
    elif sys.argv[1]=='check':audit(sys.argv[2])
    else:run_group(sys.argv[1])
