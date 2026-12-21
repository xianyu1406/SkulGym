"""Numerical routines from the frozen pilot.
The only dependency is NumPy. No game API and no network access.
Inputs are local numerical matrices. Model filenames are caller-supplied.
"""

import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import sys,math,hashlib,time,json,gzip
from pathlib import Path
from collections import Counter
import numpy as np

def load_json(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

diff=(6,7,8,11,14,15,16,27,32,34)

dims=(64,48,24,4)

def unpack(path):
    obj=load_json(path)
    assert obj['dimensions']==list(dims)
    return [np.array(obj[k],dtype=np.float32).reshape(shape)for k,shape in zip(('w0','b0','w1','b1','w2','b2'),((48,64),(48,),(24,48),(24,),(4,24),(4,)),strict=True)]

def export(path,values):
    data=dict(version=1,dimensions=list(dims))
    data.update({k:v.reshape(-1).tolist()for k,v in zip(('w0','b0','w1','b1','w2','b2'),values,strict=True)})
    if path.exists():raise FileExistsError(path)
    path.write_text(json.dumps(data,separators=(',',':'),allow_nan=False),encoding='utf8')
    assert all(np.array_equal(a,b) for a,b in zip(values,unpack(path),strict=True))

def forward(x,net):
    w0,b0,w1,b1,w2,b2=net
    h0=np.maximum(0,x@w0.T+b0)
    h1=np.maximum(0,h0@w1.T+b1)
    return 1/(1+np.exp(-np.clip(h1@w2.T+b2,-27,27))),h0,h1

def getmatrix(file):
    data=gzip.decompress(file.read_bytes()) if file.suffix=='.gz' else file.read_bytes()
    a=np.frombuffer(data,dtype='<f4').reshape(-1,56)
    assert np.isfinite(a).all()and (np.diff(a[:,47])>=0).all()
    return a

def extract(a,limit=0,seed=0,extra=False):
    k=np.flatnonzero((a[:-7,47]+21==a[7:,47])&(a[:-7,48]==a[7:,48])&(a[:-7,40]==0)&(a[:-7,41]==0)&(a[:-7,50]>0))
    if limit and len(k)>limit:k=np.sort(np.random.default_rng(seed).choice(k,limit,replace=False))
    # Additional integrity test against noncontiguous observations.
    for j in range(1,7):assert np.all(a[k+j,47]==a[k,47]+j*3)and np.all(a[k+j,48]==a[k,48])
    x=np.zeros((len(k),64),dtype=np.float32);x[:,:40]=a[k,:40]
    x[:,40]=a[k,54];x[:,41]=a[k,53];x[:,42]=np.minimum(1,a[k,44]/20.);x[:,43]=np.clip(a[k,52],0,10)/10
    for step,at in [(1,44),(3,54)]:
        before=np.maximum(0,k-step)
        ok=(a[before,47]+step*3==a[k,47])&(a[before,48]==a[k,48])
        x[:,at:at+10]=(a[k][:,diff]-a[before][:,diff])*ok[:,None]
    y=np.column_stack([a[k+d,45]-a[k,45]>.25 for d in [1,3,7,3]]).astype('f4')
    valid=np.ones_like(y)
    for d in range(3):
        m=a[k+d,49].astype(np.int32)
        intervened=((m&(32|512))>0)|(a[k+d,40]>0)|(a[k+d,41]>0)
        valid[intervened&(a[k+d,45]<=a[k,45]+.25),3]=0
    meta=np.column_stack([a[k,47],a[k,48],a[k,42],a[k,43],a[k,44],a[k,49],a[k+3,45]-a[k,45],a[k+7,46]-a[k,46]]).astype('f4')
    return x,y,valid,meta

def weights(x,meta,baseline):
    # Closeness to the two original policy thresholds. Future damage and input
    # are used only for labels and auditing, never for weighting an example.
    p=baseline[:,1]
    ready=x[:,36]
    low=1-np.clip((meta[:,2]+meta[:,4])/np.maximum(1,meta[:,3]),0,1)
    near=np.maximum(0,1-np.minimum(abs(p-.085)/.07,abs(p-.17)/.10))
    proximity=np.maximum(x[:,34],np.clip(x[:,32],0,1)*np.clip(x[:,33],0,1))
    return (1+2*ready+1.5*low+1.5*near+np.clip(proximity,0,1)).astype('f4')

def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()

def step(x,y,m,net):
    w0,b0,w1,b1,w2,b2=net
    z,a,b=forward(x,net)
    g=(z-y)*m/len(x)
    db=(g@w2)*(b>0)
    da=(db@w1)*(a>0)
    return [da.T@x,da.sum(0),db.T@a,db.sum(0),g.T@b,g.sum(0)]

def fine_tune(name,memory,cfg,root,base_model):
    x,y,mask,u=memory
    orig=unpack(base_model);net=[x.copy()for x in orig]
    n=len(x);a=[v*0 for v in net];b=[v*0 for v in net]
    weights0=mask*np.array(cfg['outputs'],dtype='f4')
    if name=='opportunity':weights0=weights0*(u/u.mean())
    rng=np.random.default_rng(cfg['seed']);k=0
    history=[];t0=time.perf_counter();cpu=time.process_time()
    for epoch in range(cfg['epochs']):
        ids=rng.permutation(n)
        for j in range(0,n,cfg['batch']):
            use=ids[j:j+cfg['batch']]
            gradients=step(x[use],y[use],weights0[use],net);k+=1
            for l,g in enumerate(gradients):
                g+=cfg['shrink']*(net[l]-orig[l])
                a[l]=.9*a[l]+.1*g;b[l]=.999*b[l]+.001*g*g
                adjusted=(a[l]/(1-.9**k))/(np.sqrt(b[l]/(1-.999**k))+1e-8)
                net[l]-=cfg['lr']*(adjusted+cfg['regularization']*net[l])
        loss=weightloss=0.
        for j in range(0,n,8192):
            ids0=slice(j,j+8192);p=forward(x[ids0],net)[0][:,1].astype('f8')
            ce=-np.log(np.clip(np.where(y[ids0,1]>0,p,1-p),1e-7,1))
            loss+=float(ce.sum());weightloss+=float((ce*u[ids0,0]).sum())
        history.append(dict(epoch=epoch+1,nll=loss/n,weighted=weightloss/float(u.sum())))
        print(name,history[-1],flush=True)
    output=root/(name+'.json');export(output,net)
    return dict(name=name,sha256=sha(output),epochs=history,updates=k,parameters=sum(x.size for x in net),
        wall=time.perf_counter()-t0,cpu=time.process_time()-cpu)

def init(seed):
    rng=np.random.default_rng(seed)
    return [rng.normal(0,.16,(48,64)).astype('<f4'),np.zeros(48,'f4'),
        rng.normal(0,.18,(24,48)).astype('<f4'),np.zeros(24,'f4'),
        rng.normal(0,.16,(4,24)).astype('<f4'),np.full(4,-3.5,'f4')]

def one(condition,seed,data,flag,cfg):
    rejected=flag[:,1].astype(bool)
    groups={'mix':np.ones(len(data),bool),'drop_stall':~rejected,
        'drop_local_quiet':flag[:,2]==0,'stall_only':rejected}
    eligible=np.flatnonzero(groups[condition]);assert len(eligible)>=cfg['n']
    # Same uniform random keys for every row shared across filtering policies.
    ordering=np.random.default_rng(seed+2).random(len(data))
    selected=eligible[np.argpartition(ordering[eligible],cfg['n']-1)[:cfg['n']]]
    selected.sort()
    anchors=Counter(map(int,flag[selected,0]))
    audit=dict(seed=seed,policy=condition,n=len(selected),tapes=len(anchors),selected=digest(selected.astype('<i8')),
        window_rate=float(data[selected,65].mean()),quiet=int(flag[selected,2].sum()),stalled=int(flag[selected,1].sum()),
        supported_seeds=dict(anchors))
    net=init(seed);rng=np.random.default_rng(seed+11)
    audit['initial']=[digest(p)for p in net]
    a=[np.zeros_like(x)for x in net];b=[np.zeros_like(x)for x in net];k=0
    q=np.asarray([.36,1,.44,.75],dtype='f4')
    for _ in range(cfg['epochs']):
        order=rng.permutation(selected)
        for first in range(0,len(order),cfg['batch']):
            matrix=data[order[first:first+cfg['batch']]]
            gradients=step(matrix[:,:64],matrix[:,64:68],matrix[:,68:]*q,net);k+=1
            for j,g in enumerate(gradients):
                a[j]=.9*a[j]+.1*g;b[j]=.999*b[j]+.001*g*g
                update=(a[j]/(1-.9**k))/(np.sqrt(b[j]/(1-.999**k))+1e-8)
                net[j]-=cfg['lr']*(update+.0035*net[j])
    assert all(np.isfinite(x).all()for x in net)
    audit['updates']=k
    return audit,net

def fit_schedule(rows,seed,data,cfg):
    net=init(seed);rng=np.random.default_rng(seed+11)
    a=[np.zeros_like(x)for x in net];b=[np.zeros_like(x)for x in net];k=0
    q=np.asarray([.36,1,.44,.75],dtype='f4')
    for _ in range(cfg['epochs']):
        order=rng.permutation(rows)
        for first in range(0,len(order),cfg['batch']):
            matrix=data[order[first:first+cfg['batch']]]
            gradients=step(matrix[:,:64],matrix[:,64:68],matrix[:,68:]*q,net);k+=1
            for j,g in enumerate(gradients):
                a[j]=.9*a[j]+.1*g;b[j]=.999*b[j]+.001*g*g
                update=(a[j]/(1-.9**k))/(np.sqrt(b[j]/(1-.999**k))+1e-8)
                net[j]-=cfg['lr']*(update+.0035*net[j])
    assert all(np.isfinite(x).all()for x in net)and k==cfg['epochs']*math.ceil(len(rows)/cfg['batch'])
    return net,k
