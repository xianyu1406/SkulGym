"""Live capacity with isolated, cold Unity clients. No changes to host settings.
Engine-only experiments do not count as registered outcome trials.
"""
from engine_run import *
from intake_alignment import evaluate
from resources import M
from capacity import needed_disk
from journal_trial import options
from collections import Counter
import ctypes as C
from ctypes import wintypes as T
from itertools import combinations

MODES={'current':{},'divisor':{'GC_FREE_SPACE_DIVISOR':'8'},
       'release':{'GC_UNMAP_THRESHOLD':'1','GC_FORCE_UNMAP_ON_GCOLLECT':'1'},
       'compact':{'GC_FREE_SPACE_DIVISOR':'8','GC_UNMAP_THRESHOLD':'1','GC_FORCE_UNMAP_ON_GCOLLECT':'1'},
       'sparse':{'GC_FREE_SPACE_DIVISOR':'2'}}
ENV_KEYS=tuple(sorted({k for q in MODES.values()for k in q}))
def layout():
    class Cache(C.Structure):
        _fields_=[('level',C.c_ubyte),('assoc',C.c_ubyte),('line',T.WORD),('size',T.DWORD),('kind',T.DWORD)]
    class Desc(C.Union):
        _fields_=[('cache',Cache),('reserved',C.c_ulonglong*2)]
    class Info(C.Structure):
        _fields_=[('mask',C.c_size_t),('kind',C.c_int),('desc',Desc)]
    api=C.WinDLL('kernel32.dll').GetLogicalProcessorInformation
    n=T.DWORD(0);api(None,C.byref(n))
    must(0<n.value<1048576 and n.value%C.sizeof(Info)==0,'Windows processor topology')
    a=(Info*(n.value//C.sizeof(Info)))();must(api(a,C.byref(n)),'unavailable CPU topology')
    cores=[v.mask for v in a if v.kind==0]
    allowed=sorted(psutil.Process().cpu_affinity())
    clusters=[v.mask for v in a if v.kind==2 and v.desc.cache.level==3]
    return dict(cores=cores,allowed=allowed,cache=clusters)
def cpus(topology,policy,slot):
    must(policy in ('os','group','pair'),'placement')
    allowed=topology['allowed'];caches=topology['cache']
    if policy=='os':return allowed
    must(caches and slot>=1,'no cache information')
    group=caches[(slot-1)%len(caches)]
    parts=[sorted(v for v in allowed if (1<<v)&(m&group))for m in topology['cores']if m&group]
    parts=[p for p in parts if p]
    # Restrict only experimental processes. Leave the first two cores of
    # each cache outside the narrow assignments on this host.
    if policy=='pair':
        i=len(parts)-2-2*((slot-1)//len(caches))
        must(i>=2,'leave foreground capacity')
        parts=parts[i:i+2]
    result=sorted(n for x in parts for n in x)
    must(result and set(result)<=set(allowed),'invalid placement')
    return result

def source_hashes():
    files=['real_capacity.py','real_capacity_review.py','engine_run.py','intake_alignment.py','resources.py','early_warning.py',
           'capacity.py','journal_trial.py','fidelity.py','evidence.py','service_review.py','session_health.py','split_review.py',
           'decision_pass.py','contact_review.py','confirmation_review.py','time_review.py','scaling_witness.py','width_trials.py']
    return {k:sha(here/k)for k in files}
def unit(label,setting,case,frames,slots=1,placement='os',worker=1,build='financial14'):
    must(setting in MODES and 1<=slots<=6 and placement in ('os','group','pair')and case in ('tree','castle','mirror','hero','chimera','twins'),'scope')
    return dict(label=slug(label),setting=setting,case=case,frames=frames,slots=slots,placement=placement,threads=worker,build=build)
def form(key,phase,rows,until,previous=(),certificate=None):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');work=e/'work'
    must(0<len(rows)<=144 and len(rows)==len({x['label']for x in rows})and time.time()<until<=time.time()+86400,'bounded')
    records={k:sha(e/'核验'/(slug(k)+'.json'))for k in previous}
    required=max(row['slots']for row in rows)
    versions={};tapes={}
    for r in rows:
        must(not(e/'实验'/r['label']).exists()and r['threads']in (0,1)and
             r['build']in ('stock','financial14')and 1<=r['frames']<=1150000,'conditions')
        binary=d/'stage9b/bin/SkulGym.dll'if r['build']=='stock'else d/'builds'/r['build']/'bin/SkulGym.dll'
        versions[r['build']]=sha(binary)
        if r['case']=='tree':
            path=e/'实验/tree01/slot01/actions.bin'
            must(path.stat().st_size>=r['frames']*4,'tape')
            tapes[r['label']]=sha(path)
    if 'financial14'in versions:
        must(versions['financial14']==read(e/'核验/rebuild14.json')['comparison']['second'],'selected program')
    first=sha(e/'基准/design02.json')
    cert=None
    if certificate:
        file=e/'核验'/(slug(certificate)+'.json')
        cert=dict(name=certificate,version=sha(file))
        for row in rows:certified(row,read(file),versions)
    approval=dict(created=stamp(),phase=phase,until=until,design=first,previous=records,certificate=cert,binaries=versions,
          topology=layout(),controls=tapes,methods=source_hashes(),schedule=rows,
          copies={str(n):sha(d/'instances'/str(n)/'prepared.json')for n in range(1,required+1)},
          engine=sha(d/'content/UnityPlayer.dll'),runtime=sha(d/'content/MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll'),
          rule='One cold launch per client. Common wall time, no missing suffix imputation. Ledger and callbacks retained. Fixed widths must match the single reference. Live runs do not enter the frozen formal outcome registry.')
    save(work/(slug(key)+'.json'),approval)
    print('REGISTERED',phase,len(rows),sum(r['slots']for r in rows),required)
def screen_plan(key,until):
    # Time, private commitment and managed heap use can move in opposite directions.
    cells=[('current','os'),('divisor','os'),('release','os'),('compact','os'),('current','group'),('current','pair'),('sparse','os')]
    rows=[unit(key+'_'+str(i).zfill(2),arm,'tree',6000,placement=location)for i,(arm,location)in enumerate(cells+cells[::-1])]
    form(key,'fixed-screen',rows,until)
def matches(row,certificate,versions):
    return row['case']==certificate['case']and row['frames']<=certificate['frames']and row['setting']==certificate['setting']and row['placement']==certificate['placement']and row['threads']==1 and row['build']=='financial14'and certificate['program']==versions[row['build']]
def certified(row,certificate,versions):
    must(matches(row,certificate,versions)and certificate['eligible']and certificate['samples']>=4 and certificate['method']==sha(here/'real_capacity_review.py'),'uncertified job')
    high=certificate['highest']
    # The cold cohort class must have an evidence envelope BEFORE opening.
    # It also has a LOWER per-process retirement boundary than the default.
    proposed=64*math.ceil((high*1.2+128)/64)
    must(proposed==certificate['reserve']and proposed<Guard().instance and proposed>=high+192,'bounded projection')
    return dataclasses.replace(Guard(),instance=proposed,ceiling=proposed-96)
def budget(s,r):
    v=s['certificate']
    if v is None:return Guard()
    f=envroot('SKUL_EVIDENCE')/'核验'/(slug(v['name'])+'.json')
    must(sha(f)==v['version'],'certificate changed')
    return certified(r,read(f),s['binaries'])
def runtime(s,r):
    root=envroot('SKUL_EVIDENCE')
    opt=dict(label=r['label'],case=r['case'],build=r['build'],threads=r['threads'],slots=r['slots'],frames=r['frames'],batch=960,
        repeats=1,mode='full'if r['case']=='tree'else'auto',tape=str(root/'实验/tree01/slot01/actions.bin')if r['case']=='tree'else None,
        timeout=3200,panel=None,emit=False,envelope=None,extra=dict(options('both'),LAB_REPLICA='shared')if r['build']!='stock'else{})
    o=argparse.Namespace(**opt)
    validate_options(o)
    return o
def idle(s,r):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');w=envroot('SKUL_REGISTER')
    must(all(not(p/'STOP').exists()for p in (e,d,w))and sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'independent engine lease')
    must(not any((p.info['name']or'').lower()=='skul.exe'for p in psutil.process_iter(['name'])),'game already present')
    must(not(e/'实验'/r['label']).exists()and s['until']>time.time(),'expired or repeated')
    must(sha(e/'基准/design02.json')==s['design']and s['methods']==source_hashes()and s['topology']==layout(),'study identity')
    must(sha(d/'content/UnityPlayer.dll')==s['engine']and sha(d/'content/MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll')==s['runtime'],'runtime')
    must(all(sha(e/'核验'/(n+'.json'))==v for n,v in s['previous'].items()),'prior check')
    if r['case']=='tree':must(sha(e/'实验/tree01/slot01/actions.bin')==s['controls'][r['label']],'fixed input')
    for i in range(1,r['slots']+1):
        path=d/'instances'/str(i);must(sha(path/'prepared.json')==s['copies'][str(i)]and not list((path/'Skul/BepInEx/plugins').iterdir()),'instance')
    src=d/'stage9b'if r['build']=='stock'else d/'builds'/r['build']
    must(sha(src/'bin/SkulGym.dll')==s['binaries'][r['build']],'actor')
def allowance(g,x,peers,width,extra,work,disk):
    known=list(peers)+[0]*(width-len(peers)-1)
    must(len(known)==width-1,'occupancy')
    reasons=g.reasons(x,known,True,x['page_total'])
    due=g.instance+sum(max(0,g.instance-v)for v in known)
    m=x['available']-max(g.commit,math.ceil(.09*x['limit']))-due-extra
    p=x['free']-g.ram-due-extra
    if min(m,p)<0:reasons.append('additional margin')
    if x['gpu_free']<g.gpu+width*g.device_start:reasons.append('vram')
    if x['cpu']>55:reasons.append('activity')
    if x['storage'].get(disk,0)<g.data_disk+width*work:reasons.append('logs')
    return dict(commit_margin=m,ram_margin=p,causes=sorted(set(reasons)))
class Pool(Controller):
    def protect(self):
        super().protect()
        must(time.time()<self.until,'end')
    def admit(self,slot):
        first=super().admit(slot)
        from intake_alignment import screen
        proof=screen(self,first)
        if proof['status']!='admitted':
            save(self.out/('denied-'+uuid.uuid4().hex[:12]+'.json'),dict(slot=slot,why=proof['reasons'],evidence=proof))
            raise RuntimeError('no headroom for additional client')
        self.protect()
        must(not self.unrelated(),'unexpected external game')
        first['paired']=proof
        return first
    def condition(self,s,peers):
        check=allowance(self.guard,s,peers,self.capacity,self.extra,self.disk_forecast,self.e.drive[0])
        reasons=['reserve swing'if x=='additional margin'else x for x in check['causes']]
        if s['page_total']!=self.base_page:reasons.append('paging')
        return dict(commit=check['commit_margin']+self.extra,physical=check['ram_margin']+self.extra,reasons=reasons,held=len(peers))
class Placement:
    def __init__(self,h,i,r,s,sync):self.h=h;self.i=i;self.r=r;self.s=s;self.sync=sync
    def wait(self,timeout):
        with self.h.mutex:
            _,p=self.h.live[self.i]
            must(Path(p.exe()).resolve()==self.h.d/'instances'/str(self.i)/'Skul/Skul.exe','private process only')
            before=p.cpu_affinity();selected=cpus(self.s['topology'],self.r['placement'],self.i)
            must(set(selected)<=set(before),'available CPUs')
            if self.r['placement']!='os':p.cpu_affinity(selected)
            actual=p.cpu_affinity()
            must(sorted(actual)==selected,'CPU placement verification')
            save(self.h.out/('slot%02d'%self.i)/'placement.json',dict(initial=before,actual=actual,mode=self.r['placement']))
        if self.sync:self.sync.wait(timeout=timeout)
    def abort(self):
        if self.sync:self.sync.abort()
def prepare_one(r,s):
    from capacity import survey
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');g=budget(s,r)
    size=needed_disk(r['frames'],960,1,1);extra=512 if r['case']=='tree'else 1408
    history=[];streak=0;first=None
    for _ in range(10):
        idle(s,r)
        samples=[v['facts']for v in survey(d,e,8,.35,g)['readings']]
        if first is None:first=samples[0]['page_total']
        tests=[allowance(g,x,[],r['slots'],extra,size,e.drive[0])for x in samples]
        spread=max(t['available']for t in samples)-min(t['available']for t in samples)
        changed=any(x['page_total']!=first for x in samples)
        good=not changed and spread<=384 and all(not t['causes']for t in tests)
        history.append(dict(samples=samples,tests=tests,spread=spread,ok=good))
        streak=streak+1 if good else 0
        if streak==2 or changed:break
    return dict(windows=history,permitted=streak==2,guard=dataclasses.asdict(g),extra=extra,log_mib=size,at=stamp())
def worker(name,i):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p);r=s['schedule'][i];o=runtime(s,r)
    idle(s,r)
    gc={k:os.environ[k]for k in ENV_KEYS if k in os.environ}
    must(gc==MODES[r['setting']],'GC arguments')
    intake=e/'work'/(name+'-receipts')/(r['label']+'.entry.json')
    allow=read(intake)
    must(allow['permitted']and allow['hash']==sha(p),'admission')
    h=Pool(r['label'],o.slots,budget(s,r));h.extra=allow['extra'];h.disk_forecast=allow['log_mib'];h.until=s['until']
    try:
        opts=vars(o).copy()
        if o.tape:opts['tape']=dict(sha=sha(Path(o.tape)),bytes=Path(o.tape).stat().st_size)
        save(h.out/'manifest.json',dict(start=stamp(),options=opts,case=h.spec['cases'][o.case],driver=sha(here/'engine_run.py'),
            protocol=sha(p),wrapper=sha(Path(__file__)),gc=gc,placement=r['placement'],intake=sha(intake)))
        h.open()
        must(h.base_page==allow['windows'][-1]['samples'][-1]['page_total'],'page change')
        sync=threading.Barrier(o.slots)if o.slots>1 else None
        with concurrent.futures.ThreadPoolExecutor(max_workers=o.slots)as pool:
            tasks=[pool.submit(client_run,h,j,o,Placement(h,j,r,s,sync))for j in range(1,o.slots+1)]
            rows=[item.result()for item in tasks]
        values=[v['records'][0]for v in rows]
        length=max(v['monotone_end']for v in values)-min(v['monotone_begin']for v in values)
        frames=sum(v['frames']for v in values)
        save(h.out/'timing.json',dict(records=rows,interval=length,frames=frames,rate=frames/length,realtime=frames/(60*length),at=stamp()))
    finally:h.close()
    must(not h.halted.is_set(),'watcher')
    print('FINISHED',r['label'],frames)
def launch(name):
    from real_capacity_review import inspect_run
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    book=p.parent/(name+'-receipts');book.mkdir()
    for i,r in enumerate(s['schedule']):
        k=r['label'];pre=prepare_one(r,s)
        save(book/(k+'.entry.json'),dict(pre,hash=sha(p),index=i))
        if not pre['permitted']:print('HELD',i,k,pre['windows'][-1]['tests'][-1],flush=True);return
        print('START',i,k,stamp(),flush=True)
        env={k:v for k,v in os.environ.items()if k not in ENV_KEYS};env.update(MODES[r['setting']])
        t=time.perf_counter()
        run=subprocess.run([sys.executable,'-B','-u',str(Path(__file__)),'one',name,str(i)],cwd=here,capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW,env=env)
        seconds=time.perf_counter()-t
        h=e/'实验'/k
        (book/(k+'.out')).write_bytes(run.stdout+run.stderr)
        save(book/(k+'.json'),dict(code=run.returncode,study=sha(p),completed=stamp(),elapsed=seconds,
             receipts={v:sha(h/v)for v in ('timing.json','manifest.json','safety.json','preflight.json')if(h/v).exists()}))
        if run.returncode:
            print('INCOMPLETE',k,(run.stdout+run.stderr)[-500:].decode(errors='replace'));return
        verified=inspect_run(p,s,i)
        save(book/(k+'.verified.json'),verified)
        print('PASS',i,k,verified['n'],round(verified['rate'],2),round(verified['peak']),verified['issues'],flush=True)
        if verified['issues']:print('WITHHELD',k,flush=True);return
    print('PASS COMPLETE',name,len(s['schedule']),stamp(),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='one':worker(sys.argv[2],int(sys.argv[3]))
    else:launch(sys.argv[1])
