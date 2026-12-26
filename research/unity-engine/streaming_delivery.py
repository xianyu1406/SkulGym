"""Interruptible, bounded-memory readback audit for closed data only.
A completed receipt binds the entire raw meter and its identified action prefix.
No clients or training jobs can be started from this reader.
"""
from engine_run import *
from delivery_audit import key_edges
from key_review import compare,ALL
from resources import System
import csv,numpy as np

class Gate:
    def __init__(self,e,d):
        self.hw=System();self.limit=Guard();self.disks=[e,d];self.checked=-1.;self.count=0;self.low={};self.start=time.perf_counter()
    def ensure(self):
        now=time.perf_counter()
        if now-self.checked<.4:return
        q=self.hw.snapshot();g=self.limit
        free=shutil.disk_usage(os.environ.get('SystemDrive','C:')+'/').free//2**20
        self.checked=now;self.count+=1
        for key,value in [('commit',q['available']),('ram',q['free']),('C',free)]:
            self.low[key]=min(self.low.get(key,value),value)
        if (q['free']<g.ram+128 or q['available']<max(g.commit,math.ceil(.09*q['limit']))+128 or free<g.sys_disk or
            any((h/'STOP').exists()or shutil.disk_usage(h).free//2**20<g.data_disk for h in self.disks)):
            raise InterruptedError('reserve for bounded offline reader')
    def status(self):
        return dict(low=self.low,samples=self.count,elapsed=time.perf_counter()-self.start)

def identity(p):
    s=p.stat()
    return [s.st_size,s.st_mtime_ns,s.st_ino]
def read_trace(f,guard=None,width=4096):
    home=f.parent;j=int(f.stem.split('-')[1]);episode=home/('e%03d'%j);layout=f.with_suffix('.layout')
    fmt=layout.read_text('utf-8-sig').splitlines();cols=fmt[0].split();index={k:i for i,k in enumerate(cols)}
    must(fmt[3]=='Null'and len(index)==len(cols)and width>0,'schema')
    native='inputClear'in index;rowbytes=8*len(cols);sign=identity(f)
    must(0<rowbytes<4096 and sign[0]%rowbytes==0,'frame alignment')
    prior=episode/'entry.json'if(episode/'entry.json').is_file()else home/'entry.json'
    last=int(read(prior).get('held',0))if prior.exists()else 0;old=None
    raw=hashlib.sha256();commands=hashlib.sha256();start=0;changes=Counter()
    errors=Counter();first={};keys=Counter();at={};examples=[]
    with f.open('rb',buffering=1024*1024)as stream:
        while True:
            if guard:guard.ensure()
            buf=stream.read(width*rowbytes)
            if not buf:break
            raw.update(buf);a=np.frombuffer(buf,dtype='<f8').reshape(-1,len(cols))
            def get(k):return a[:,index[k]]
            def col(k):return get(k).astype('i8')
            def flag(k,b):
                if b.any():
                    errors[k]+=int(np.count_nonzero(b));first.setdefault(k,start+int(np.argmax(b)))
            mask=get('mask').astype('<i4');held=col('held');pressed=col('pressed');released=col('released')
            n=len(a);commands.update(mask.tobytes());down,up=key_edges(mask,last)
            flag('order',get('tick')!=np.arange(start,start+n))
            flag('range',(get('mask')!=mask)|(mask<0)|(mask>=262144)|((mask&3)==3)|((mask&12)==12))
            flag('bits',get('sampled')!=ALL);flag('held',get('held')!=mask)
            flag('pressed',get('pressed')!=down);flag('released',get('released')!=up)
            flag('bind',get('bind')!=get('unity'));flag('step',get('unityNext')!=get('unity')+1)
            flag('discontinuity',np.r_[False if old is None else get('unity')[0]!=old,np.diff(get('unity'))!=1])
            flag('sensor',get('readerr')!=0)
            changes.update(pressed=int(np.count_nonzero(down)),released=int(np.count_nonzero(up)))
            # The two audits use previous mask and previous held, respectively.
            if not start:prior_held=last
            down0,up0=key_edges(held,prior_held)
            bad=(pressed!=down0)|(released!=up0);clear=np.zeros_like(bad)
            if native:
                reset=col('inputClear')
                q=compare(held,pressed,released,prior_held,reset,col('inputBefore'),col('inputLast'))
                failures=(col('inputSeen')!=ALL)|(col('inputEnabled')!=ALL)|(col('inputDuplicate')!=0)|(col('inputTime')!=col('unity'))
                for name,v in q.items():
                    if not name.startswith('raw_'):failures|=v
                clear=bad&~failures&(reset!=0)
                keys['native_conflict']+=int(failures.sum());keys['cleared_ticks']+=int(np.count_nonzero(reset))
            for key,v in [('adjacent',bad),('with_native_clear',clear),('unresolved_edge',bad&~clear)]:
                if v.any():keys[key]+=int(np.count_nonzero(v));at.setdefault(key,start+int(np.argmax(v)))
            for k in np.flatnonzero(bad)[:max(0,8-len(examples))]:
                examples.append(dict(tick=start+int(k),observed_clear=bool(clear[k])))
            # Continuity compares consecutive current-frame IDs for every chunk.
            # The independent step check covers current/next disagreement in the same row.
            old=float(get('unity')[-1])+1.;last=int(mask[-1]);prior_held=int(held[-1]);start+=n
    must(start*rowbytes==sign[0]and identity(f)==sign,'changed meter')
    source=None;proof=dict(meter=raw.hexdigest(),identity=sign,layout=sha(layout),prior=sha(prior)if prior.is_file()else None)
    if start==0:return dict(n=0,complete=False,errors={'empty':1}),None,proof
    for path in (home/('sample-%03d/actions.bin'%j),episode/'requested.bin',home/'actions.bin'):
        if not path.is_file():continue
        source=path.relative_to(home).as_posix()
        with path.open('rb')as stream:bits=stream.read(4*start)
        proof['stored']=hashlib.sha256(bits).hexdigest()
        if len(bits)!=4*start or proof['stored']!=commands.hexdigest():errors['saved_mask_stream']+=1
        break
    expected=None;endfile=episode/'result.json';alternate=home.parent/'micro.json'
    if endfile.is_file():
        r=read(endfile);expected=r.get('frames',r.get('end'));proof['endpoint']=sha(endfile)
    elif alternate.is_file():
        expected=read(alternate)['frames'];proof['endpoint']=sha(alternate)
    if expected is not None and expected!=start:errors['extent']+=1
    report=dict(n=start,complete=not errors and expected==start,mode=fmt[4],episode=j,verified_actions=source,key_changes=changes,errors=errors,first=first,masks=commands.hexdigest())
    detail=dict(native_history=native,counts=keys,first=at,examples=examples)
    return report,detail,proof

def read_rows(e,cut):
    folder=e/'成本'/slug(cut);p=folder/'attempts.csv';s=read(folder/'summary.json')
    must(sha(p)==s['table']and not s['active_at_open'],'unsealed cohort')
    with p.open(encoding='utf-8-sig')as f:rows=list(csv.DictReader(f))
    must(len({q['tag']for q in rows})==len(rows)==s['closed'],'coverage')
    return rows
def audit(cut,cache):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    target=e/'核验'/slug(cache);target.mkdir(exist_ok=True)
    guard=Gate(e,d)
    hashes={k:sha(here/k)for k in ('streaming_delivery.py','key_review.py','delivery_audit.py')}
    tried=new=size=0
    try:
        guard.ensure()
        for q in read_rows(e,cut):
            guard.ensure();name=slug(q['tag']);h=e/'实验'/name
            rec=target/(name+'.json');source=sha(h/'safety.json')
            must(source==q['safety'],'safety')
            paths={p.relative_to(h).as_posix():p for p in h.glob('slot*/meter-*.f64')}
            if rec.exists():
                z=read(rec)
                must(z['version']==hashes and z['safety']==source and set(z['items'])==set(paths),'cache mismatch')
                for k,p in paths.items():must(z['items'][k]['seal']['identity']==identity(p),'stale observation')
            else:
                a={}
                for k,p in paths.items():
                    base,detail,proof=read_trace(p,guard)
                    a[k]=dict(basic=base,history=detail,seal=proof);size+=proof['identity'][0]
                save(rec,dict(version=hashes,safety=source,items=a));new+=1
            tried+=1
            if tried%100==0:print('OBSERVED',tried,new,size//2**20,guard.status(),flush=True)
    except InterruptedError:
        print('HELD',tried,new,size,guard.status(),flush=True);return
    print('SEALED',tried,new,size,guard.status(),flush=True)
if __name__=='__main__':audit(*sys.argv[1:3])
