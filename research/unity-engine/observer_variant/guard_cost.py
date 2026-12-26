"""Measure full user-profile protection inside a live frame loop.
No handle or digest cache. All old inputs, roles and safety rules are retained.
"""
from feed_trials import *
from packet_wire import identity as transport_signature
import feed_trials
from profile_io import ReadEveryByte
from statistics import geometric_mean
import csv

def guards():
    return {k:sha(here/k)for k in ('guard_cost.py','profile_io.py','packet_wire.py','test_profile_io.py','feed_trials.py','engine_run.py','resources.py')}

class Measured:
    def __init__(self,lib,goal):
        self.library=lib;self.goal=goal;self.requests=0;self.seconds=0.;self.stale=False;self.lock=threading.Lock()
    def __getattr__(self,name):return getattr(self.library,name)
    def profile_hashes(self):
        with self.lock:
            a=time.perf_counter();v=self.library.profile_hashes();self.seconds+=time.perf_counter()-a;self.requests+=1
            if v!=self.goal or self.stale:
                self.stale=True
                raise RuntimeError('protected file changed')
            return v
    def finish(self):
        if self.library.profile_hashes()!=self.goal or self.stale:raise RuntimeError('protected file changed')
        return dict(rechecks=1,requests=self.requests,seconds=self.seconds,count=len(self.goal),invalid=False)

def plan(tag,until,prior,variant='bin',cadence=1):
    e=envroot('SKUL_EVIDENCE')
    a=read(e/'核验'/(slug(prior)+'.json'));q=read(e/'核验/saveio26.json')
    must(a['phase']=='paired'and a['conformant']and a['methods']==transport_signature()and
         q['code']==sha(here/'profile_io.py')and q['checks']==960 and variant in ('bin','text')and cadence in (1,8),'baseline')
    if variant=='bin':
        must(all(z['effect']['rate']>=1.025 for z in a['contrasts']if z['batch']==1),'single reply treatment')
    jobs=[]
    for c in ('tree','hero'):
        for enabled in ([False,True,True,False]if c=='tree'else[True,False,False,True]):
            r=condition(c,build='streamwire26');r['flags'].update(LAB_FEED='packet',LAB_WIRE=variant)
            r.update(live=True,step_batch=cadence,extension=source_identity(),link=transport_signature(),file_scope=guards(),compact=enabled)
            jobs.append(r)
    register(tag,jobs,until,'Complete live file verification for every request; fresh enumeration, fresh file reads, same SHA-256. Local controller time only. No skipping any read or delaying emergency checks. Retain all interruptions.',previous=[prior,'saveio26'])
def step(tag,i):
    e,p,s,r,book=sources(tag,i)
    must(r['file_scope']==guards()and r['link']==transport_signature(),'code binding')
    current=feed_trials.Pool
    class Guarded(current):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.lib=(ReadEveryByte if r['compact']else Measured)(self.lib,self.before)
        def close(self):
            super().close()
            save(self.out/'host-files.json',dict(self.lib.finish(),program=sha(Path(__file__)),compact=r['compact']))
    # A fresh worker supplies a wrapper around only the read path.
    try:
        feed_trials.Pool=Guarded
        feed_trials.inner(tag,i)
    finally:feed_trials.Pool=current
def readout(name,i):
    e,p,s,r,book=sources(name,i);k=r['label'];h=e/'实验'/k
    x=check_one(name,i);doc=h/'host-files.json';v=read(doc)
    counts=x['measure']['replies']
    must(not v['invalid']and v['compact']==r['compact']and v['program']==sha(Path(__file__))and v['requests']>=counts and
         v['count']==read(h/'preflight.json')['profiles_count']and x['eligible']and r['file_scope']==guards(),'guard coverage')
    if r['compact']:must(v['rechecks']>=2+counts//128,'independent reference checks')
    slot=h/'slot01';a=read(slot/'decode.json')
    must(not a['field_errors']and a['fields']==368 and a['samples']==(counts+1 if r['flags']['LAB_WIRE']=='bin'else 0),'fields')
    return dict(command=r,metrics=x,profile=v,receipt=sha(doc),decoding=sha(slot/'decode.json'))
def launch(tag):
    e,p,s,_,book=sources(tag,0);book.mkdir()
    for i,r in enumerate(s['schedule']):
        k=r['label'];pre=screen(s,r);save(book/(k+'.entry.json'),dict(pre,hash=sha(p),index=i))
        if not pre['permitted']:print('HELD',i,k);return
        print('START',i,k,stamp(),flush=True);t=time.perf_counter()
        run=subprocess.run([sys.executable,'-B','-u',str(Path(__file__)),'one',tag,str(i)],cwd=here,capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,env={a:b for a,b in os.environ.items()if a not in ENV_KEYS})
        h=e/'实验'/k;(book/(k+'.out')).write_bytes(run.stdout+run.stderr)
        save(book/(k+'.json'),dict(code=run.returncode,plan=sha(p),at=stamp(),wall=time.perf_counter()-t,
            hashes={f:sha(h/f)for f in ('safety.json','timing.json','manifest.json','preflight.json')if (h/f).is_file()}))
        if run.returncode:print('INCOMPLETE',k,(run.stdout+run.stderr)[-420:].decode(errors='replace'));return
        v=readout(tag,i);save(book/(k+'.verified.json'),v)
        print('PASS',i,k,round(v['metrics']['measure']['active_hz'],1),v['profile']['requests'],flush=True)
    print('PASS COMPLETE',tag,len(s['schedule']),stamp())
def analyze(tag):
    e,p,s,_,book=sources(tag,0);data=[];groups=defaultdict(list)
    for i,r in enumerate(s['schedule']):
        item=readout(tag,i)
        must(read(book/(r['label']+'.verified.json'))==json.loads(json.dumps(item)),'same evidence')
        groups[(r['case'],r['compact'])].append(item);data.append(item)
    result=[]
    for case in sorted({k[0]for k in groups}):
        left,right=groups[case,False],groups[case,True]
        must(len(left)==len(right)==2,'replicates')
        def summarize(v):
            return dict(rate=geometric_mean(z['metrics']['measure']['active_hz']for z in v),
                        native=geometric_mean(z['metrics']['measure']['inside_update_hz']for z in v),
                        gap=geometric_mean(z['metrics']['measure']['control_gap_us']for z in v),
                        per_file_round=1.e6*sum(z['profile']['seconds']for z in v)/sum(z['profile']['requests']for z in v))
        a=summarize(left);b=summarize(right);result.append(dict(case=case,base=a,stream=b,relative={k:b[k]/a[k]for k in a}))
    save(e/'核验'/(tag+'_result.json'),dict(spec=sha(p),readout=guards(),groups=result,records=data))
    for r in result:print(r)
if __name__=='__main__':
    if sys.argv[1]=='one':step(sys.argv[2],int(sys.argv[3]))
    elif sys.argv[1]=='inspect':analyze(sys.argv[2])
    else:launch(sys.argv[1])
