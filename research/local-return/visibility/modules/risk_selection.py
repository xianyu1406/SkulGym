"""Matched training coverage diagnostic, no validation or game API in this file.
The first argument is a directory of verify-only numerical training shards.
Each arm receives the same input count, original optimizer, and starting weights.
"""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
from collections import Counter
from pathlib import Path
from zipfile import ZipFile
import json,hashlib,math,sys,time,platform,io,gzip,contextlib,datetime
import numpy as np
from learning import extract,digest,fine_tune,forward,unpack,weights
load=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
stamp=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
def require(v,s):
    if not v:raise ValueError(s)
def lock(f,item):
    canonical=json.dumps(item,ensure_ascii=False,sort_keys=True,indent=1,allow_nan=False)+'\n'
    if f.exists():require(f.read_text(encoding='utf8')==canonical,'changed '+f.name)
    else:
        with f.open('x',encoding='utf8',newline='\n')as fp:fp.write(canonical)
def gather(d,repo,spec):
    meta=load(d/'manifest.json')
    for k,file in [('sample','manifest.json'),('matrix','matrix.json'),('optimizer','fit_protocol.json'),('source','original.json'),('kernel','learning.py')]:
        require(sha(d/file)==spec[k],k)
    for name,h in meta['shards'].items():
        path=repo/(name+'.zip')
        require(path.resolve().is_relative_to(repo.resolve()) and sha(path)==h,'shard '+name)
    total=spec['counts'];original=load(d/'matrix.json');count=Counter(q['seed']for q in meta['samples'])
    n=total['positive_mark']+total['zero_mark'];table=np.empty((n,72),dtype='<f4')
    net=unpack(d/'original.json');sy=0;rows=[];witness=[];lags=0
    for j,(q,prior)in enumerate(zip(meta['samples'],original,strict=True)):
        seg=q['segment'];require(seg in meta['shards'],'unknown shard')
        with ZipFile(repo/(seg+'.zip'))as z:data=z.read(seg+'/'+q['member'])
        require(hashlib.sha256(data).hexdigest()==q['source'],'source')
        a=np.frombuffer(gzip.decompress(data),dtype='<f4').reshape(-1,56)
        require(np.isfinite(a).all()and np.all(np.diff(a[:,47])>0),'timeline')
        # The selection predicate is the only replacement. No risk values
        # are used by the input extractor or by the original training weights.
        filled=a.copy();filled[:,50]=1
        x,y,mask,m=extract(filled)
        t=a[:,47];i=np.searchsorted(t,m[:,0])
        require(np.array_equal(t[i],m[:,0]),'observation indices')
        p=np.searchsorted(t,t[i]-9)
        lags+=int(np.count_nonzero((t[p]+9==t[i])&(a[p,48]==a[i,48])&(p!=i-3)))
        high=np.flatnonzero(a[i,50]>0);low=np.flatnonzero(a[i,50]==0)
        require(len(high)+len(low)==len(i),'nonnegative marker')
        cap=int(52000/math.sqrt(count[q['seed']]))
        original_rows=high if len(high)<=cap else np.sort(np.random.default_rng(q['seed']+j).choice(high,cap,replace=False))
        require(len(original_rows)==q['size']==prior['n']and len(high)>=q['size'],'historical thinning')
        for v,key in [(x,'x'),(y,'y'),(mask,'mask')]:
            require(digest(v[original_rows])==prior[key],'sample identity '+key)
        u=weights(x[original_rows],m[original_rows],forward(x[original_rows],net)[0]).reshape(-1,1)
        require(digest(u)==prior['value'],'manifest reconstruction')
        k=len(original_rows)*len(low)//len(i)
        require(k>1 and k<=len(low),'selection volume')
        block=slice(sy,sy+len(i));table[block,:64]=x;table[block,64:68]=y;table[block,68:]=mask
        rows.append((original_rows+sy,low+sy,k))
        witness.append(dict(tape=j,trace=q['trace'],n=len(original_rows),available=len(i),zero=len(low),kept_positive=int(y[original_rows,1].sum()),
            pool_zero_positive=int(y[low,1].sum()),slots=k,orig=digest(original_rows.astype('<i8'))))
        sy+=len(i)
    require(sy==n and sum(k for a,b,k in rows)==total['changed']and sum(len(a)for a,b,k in rows)==total['n']and
            sum(len(b)for a,b,k in rows)==total['zero_mark'] and len(rows)==41 and len(count)==14 and lags==5,'population sizes')
    return rows,table,witness
def positions(rows,seed,offset):
    draw=np.random.default_rng(seed+offset);plan={'A':[],'P':[],'B':[]};per=[]
    base=0
    for k,(old,zero,n)in enumerate(rows):
        require(len(old)>=n>1 and len(zero)>=n,'subsample')
        index=draw.choice(len(old),n,replace=False)
        replacement=draw.choice(zero,n,replace=False)
        p,b=old.copy(),old.copy()
        p[index]=old[np.roll(index,1)];b[index]=replacement
        require(np.array_equal(np.sort(p),old) and np.array_equal(p!=old,b!=old)and np.count_nonzero(p!=old)==n,'placement')
        plan['A'].append(old);plan['P'].append(p);plan['B'].append(b)
        per.append(dict(index=k,base=base,moved=n,positions=digest(index.astype('<i8')),new=digest(replacement.astype('<i8'))))
        base+=len(old)
    final={k:np.concatenate(v)for k,v in plan.items()}
    require(all(len(np.unique(v))==base for v in final.values()),'repeated row')
    return final,per
def fit(d,repo,output,which=None):
    if not __debug__:raise ValueError('run without -O')
    try:
        import psutil
        proc=psutil.Process()
        if os.name=='nt':proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except ImportError:proc=None
    file=d/'risk_selection.json'
    require(sha(file)=='2c8734293733e82e3e1a937b5129a946bae10aa91dacc247b7b70b0d26cf12bf','intent')
    plan=load(file);started=stamp();t0=time.perf_counter();cpu=time.process_time()
    rows,raw,evidence=gather(d,repo,plan)
    output.mkdir(exist_ok=False,parents=True)
    lock(output/'population.json',evidence)
    opt=load(d/'fit_protocol.json');require(opt['epochs']==plan['epochs'],'steps')
    suffix='all'if which is None else'all arms of one training draw'
    print('PASS source arrays and identity',raw.shape,suffix,flush=True)
    fits=[]
    for seed in plan['draws']if which is None else[plan['draws'][which]]:
        variants,change=positions(rows,seed,plan['selector_seed_offset'])
        loc=output/str(seed);loc.mkdir();lock(loc/'positions.json',change)
        for arm in 'APB':
            job=loc/arm;job.mkdir();ids=variants[arm]
            c0=time.process_time();a0=time.perf_counter()
            # Explicit contiguous arrays; unweighted continuation never reads
            # the runtime marker. Ones only affect the printed diagnostic mean.
            data=raw[ids];parts=[np.ascontiguousarray(data[:,k:l])for k,l in ((0,64),(64,68),(68,72))]
            del data
            parts.append(np.ones((len(ids),1),dtype='f4'))
            with contextlib.redirect_stdout(io.StringIO()):
                obj=fine_tune('uniform',parts,dict(opt,seed=seed+plan['shuffle_seed_offset']),job,d/'original.json')
            require(obj['updates']==plan['updates']and obj['sha256']==sha(job/'uniform.json'),'fitted parameters')
            record=dict(seed=seed,arm=arm,selection=digest(ids.astype('<i8')),positions=sha(loc/'positions.json'),
                  positive=int(parts[1][:,1].sum()),n=len(ids),parameters=obj['sha256'],steps=obj['updates'],epochs=obj['epochs'],
                  time=time.perf_counter()-a0,cpu=time.process_time()-c0)
            fits.append(record);lock(job/'record.json',record)
            print('fit',seed,arm,record['positive'],obj['sha256'][:12],round(record['time'],2),flush=True)
            del parts
        require(fits[-3]['positive']==fits[-2]['positive'],'paired control')
    require(len(fits)==(36 if which is None else 3),'fit scope')
    result=dict(registered=sha(file),program=sha(Path(__file__)),python=platform.python_version(),numpy=np.__version__,population=sha(output/'population.json'),
        fits=fits,start=started,end=stamp(),wall=time.perf_counter()-t0,cpu=time.process_time()-cpu,
        peak=getattr(proc.memory_info(),'peak_wset',proc.memory_info().rss)if proc else None)
    lock(output/'trained.json',result)
    print('PASS frozen fits',len(fits),sha(output/'trained.json'),result['wall'],result['peak'],flush=True)
if __name__=='__main__':
    if len(sys.argv)not in (3,4):raise SystemExit('python -B risk_selection.py SHARD_DIRECTORY NEW_OUTPUT_DIRECTORY [0-11]')
    fit(Path(__file__).resolve().parent,Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),int(sys.argv[3]) if len(sys.argv)==4 else None)
