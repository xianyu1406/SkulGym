"""An engineering-only update path. Changes only a throw-away RAM copy.

The behavior controller, test splits and all model files are read-only. The
timed learner consumes the actual ready samples, updates once per full batch
plus the final remainder, and never feeds a model back to the running game.
"""
from __future__ import annotations
from engine_run import *
import queue,importlib.util
import numpy as np
def load_algorithm():
    path=here.parent/'local-return/replication/learning.py'
    spec=importlib.util.spec_from_file_location('lab_replica',path)
    code=importlib.util.module_from_spec(spec);spec.loader.exec_module(code)
    return code
algo=load_algorithm()

class Scratch:
    def __init__(self,weights,limit=3072):
        self.batch=limit
        self.file=weights;self.identity=sha(weights)
        self.orig=algo.unpack(weights);self.net=[v.copy()for v in self.orig]
        self.a=[v*0 for v in self.net];self.b=[v*0 for v in self.net]
        self.tails=np.empty((0,56),dtype='f4')
        self.pending=[np.empty((0,k),dtype='f4')for k in (64,4,4)]
        self.fingerprints=[hashlib.sha256()for _ in range(3)]
        self.total=0;self.steps=0;self.raw=0;self.last=-1;self.ml=0.;self.extract=0.;self.cpu=0.;self.lag=[]
        self.peak=0;self.feed_count=0
    def train(self,final):
        while len(self.pending[0])>=self.batch or (final and len(self.pending[0])):
            v=time.perf_counter()
            x,y,valid=[np.ascontiguousarray(q[:self.batch])for q in self.pending]
            self.pending=[np.ascontiguousarray(q[self.batch:])for q in self.pending]
            self.steps+=1;k=self.steps
            g=algo.step(x,y,valid*np.array([.36,1,.44,.75],dtype='f4'),self.net)
            for i,grad in enumerate(g):
                grad+=.0001*(self.net[i]-self.orig[i])
                self.a[i]=.9*self.a[i]+.1*grad;self.b[i]=.999*self.b[i]+.001*grad*grad
                update=(self.a[i]/(1-.9**k))/(np.sqrt(self.b[i]/(1-.999**k))+1e-8)
                self.net[i]-=.00038*(update+.0035*self.net[i])
                must(np.isfinite(self.net[i]).all(),'numeric update')
            self.ml+=time.perf_counter()-v
    def feed(self,raw,queued):
        start=time.thread_time();t=time.perf_counter();self.lag.append(t-queued);self.feed_count+=1
        x=np.frombuffer(raw,'<f4').reshape(-1,56);self.raw+=len(x)
        a=np.vstack((self.tails,x))
        must(np.isfinite(a).all() and np.all(np.diff(a[:,47])>0),'invalid experience stream')
        if len(a)>7:
            data,y,valid,meta=algo.extract(a)
            keep=meta[:,0]>self.last
            self.last=float(a[-8,47])
            self.total+=int(keep.sum())
            for i,part in enumerate((data,y,valid)):
                subset=np.ascontiguousarray(part[keep])
                self.fingerprints[i].update(subset.tobytes())
                self.pending[i]=np.concatenate((self.pending[i],subset),axis=0)
        self.tails=a[-10:].copy()
        self.peak=max(self.peak,len(self.pending[0]))
        self.extract+=time.perf_counter()-t
        self.train(False)
        self.cpu+=time.thread_time()-start
    def finish(self):
        t=time.thread_time();self.train(True);self.cpu+=time.thread_time()-t
        must(sha(self.file)==self.identity,'original parameters changed')
        updated=hashlib.sha256(b''.join(a.tobytes()for a in self.net)).hexdigest()
        old=hashlib.sha256(b''.join(a.tobytes()for a in self.orig)).hexdigest()
        must((old!=updated)==(self.steps>0),'update not executed')
        return dict(controller=self.identity,initial=old,scratch_hash=updated,raw_samples=self.raw,eligible=self.total,
          source_hash=[v.hexdigest()for v in self.fingerprints],batch=self.batch,updates=self.steps,
          queue_latency=summary(self.lag),max_unconsumed_samples=self.peak,learner_cpu=self.cpu,
          extracts=self.extract,optimizer=self.ml,notifications=self.feed_count)
class Online:
    def __init__(self,filename,weights,asynchronous,batch):
        self.model=Scratch(weights,batch);self.file=filename;self.n=0;self.failed=None;self.queue=None
        self.readtime=0.;self.start=None
        if asynchronous:
            self.queue=queue.Queue(4)
            self.thread=threading.Thread(target=self.consume,daemon=True);self.thread.start()
    def consume(self):
        try:
            while True:
                row=self.queue.get()
                if row is None:return
                self.model.feed(*row)
        except BaseException: self.failed=traceback.format_exc()
    def send(self,msg):
        if self.failed:raise RuntimeError(self.failed)
        if self.queue is None:
            if msg is not None:self.model.feed(*msg)
        else:self.queue.put(msg,timeout=5)
    def poll(self):
        at=time.perf_counter()
        if self.file.exists():
            with self.file.open('rb')as r:
                r.seek(self.n);data=r.read()
            if data:
                must(len(data)%224==0,'partial row from flushed stream')
                self.n+=len(data);self.readtime+=time.perf_counter()-at
                self.send((data,time.perf_counter()))
    def finish(self):
        self.poll();self.send(None)
        if self.queue is not None:
            self.thread.join(timeout=15)
            must(not self.failed and not self.thread.is_alive(),'learner consumer incomplete')
        start=time.perf_counter()
        marks=self.model.finish();marks['reads']=self.readtime
        marks['remainder']=time.perf_counter()-start
        return marks

def recording_root(home,settings):
    # The service retains each observation stream in a separate directory.
    # Its CPU learning probe still runs one bounded episode.
    return home/'sample-000'if settings.get('LAB_WARM')=='1'else home

def independently_check(path,weights,stats):
    a=algo.getmatrix(path)
    x,y,mask,meta=algo.extract(a)
    must(len(a)==stats['raw_samples']and len(x)==stats['eligible'],'stream sample count')
    must([algo.digest(arr)for arr in (x,y,mask)]==stats['source_hash'],'stream versus contiguous extraction')
    model=Scratch(weights,stats['batch'])
    model.pending=[x,y,mask];model.train(True)
    must(model.finish()['scratch_hash']==stats['scratch_hash'] and model.steps==stats['updates'],'numerical replay')

def run_one(label,case,budget,build,workers,mode,batch=3072,extra=None):
    must(mode in ('sync','overlap')and 0<budget<=240000 and 1<=batch<=8192,'microbenchmark only')
    h=Controller(slug(label));p=h.out/'slot01';p.mkdir()
    settings=dict(PILOT_FIT_OBSERVE='yes',LAB_RECORD='1',LAB_RANDOM='0')
    if extra:settings.update(extra)
    opt=argparse.Namespace(mode='learn',build=build,case=case,tape=None,threads=workers,slots=1,repeats=1,frames=budget,extra=settings,batch=960)
    v=h.spec['cases'][case];weights=h.ref/'models/forecast.json';save(p/'start.json',v['wallet'])
    save(h.out/'manifest.json',dict(options=vars(opt),scratch=mode,batch=batch,behavior='frozen',case=v,algorithm=sha(Path(algo.__file__)),
         clock=stamp(),driver=sha(here/'engine_run.py'),code=sha(Path(__file__))))
    game=None;start=time.perf_counter()
    try:
        h.open();game=Game(h,1,p,opt)
        log=recording_root(p,settings)
        stream=Online(log/'experience.f32',weights,mode=='overlap',batch)
        game.launch();h.phase[1]='reset'
        state=game.conn.call('reset',**v['request'])['state']
        from pilot.options import verify_profile
        verify_profile(state,v['request']['difficulty'],v['request']['techMask'])
        must(state['seed']==v['request']['seed'] and state['traits']==v['request']['traits']and state['frame']==0 and not state['rookie'],'start')
        save(p/'entry.json',state)
        started=time.perf_counter();t=0;cpu0=time.process_time()
        while t<budget and not state['outcome'] and not state['stop']:
            h.protect();h.phase[1]='consume/'+str(t)
            count=min(budget-t,opt.batch)
            state=game.conn.call('auto',frames=count)['state']
            must(t<state['frame']<=t+count and (t+count==state['frame']or state['outcome']or state['stop']),'episode clock')
            must(state['difficulty']==v['request']['difficulty']and not state.get('sensorError')and not state['rookie'],'observation')
            t=state['frame'];stream.poll()
        last=time.perf_counter()
        metrics=stream.finish();final=time.perf_counter()
        cputime=time.process_time()-cpu0
        save(p/'latest.json',state)
        status=game.close();game=None
        cold=time.perf_counter()-start
        must(status['code']==0 and not status['forced']and not status['error'],'shutdown')
        must(t*4==(log/'actions.bin').stat().st_size and read(log/'latency.json')['frames']==t,'complete actor')
        must(metrics['updates']>0,'no training opportunity')
        before=time.perf_counter()
        independently_check(log/'experience.f32',weights,metrics)
        metrics.update(frames=t,active=final-started,actor_interval=last-started,drain=final-last,
               total_seconds=cold,active_throughput=t/(final-started),wall_throughput=t/cold,eligible_per_second=metrics['eligible']/(final-started),
               python_cpu=cputime,verification=time.perf_counter()-before,mode=mode,worker_count=workers,terminal=state['outcome']or('stalled'if state['stop']else'budget'))
        save(h.out/'micro.json',metrics)
        print('PASS measured updates',label,t,metrics['eligible'],metrics['updates'],round(metrics['active_throughput'],2),flush=True)
    except BaseException as exc:
        save(h.out/'failure.json',dict(note=str(exc)[:400],detail=traceback.format_exc()[-700:]));raise
    finally:
        try:
            if game:game.close()
        finally:h.close()
if __name__=='__main__':
    label,case,ticks,build,jobs,mode=sys.argv[1:7]
    must(len(sys.argv)in (7,8,9),'label, case, inputs, build, workers, consumer, optional settings, optional batch')
    batch=int(sys.argv[8])if len(sys.argv)>8 else 3072
    run_one(label,case,int(ticks),build,int(jobs),mode,batch=batch,extra=json.loads(sys.argv[7])if len(sys.argv)>7 else None)
