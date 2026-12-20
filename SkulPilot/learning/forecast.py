"""Time-local prediction of threat from geometry and motion, without level or character IDs.

Sample at game ticks t, t-3, t-9. Targets are observed incoming damage within
3/9/21 ticks, and 9-tick outcomes not censored by an earlier evasive action.
The last target is conditioned on observed exposure, not a causal effect.
"""
from pathlib import Path
import os,sys,json,gzip,argparse,hashlib,random,collections,math
os.environ['OMP_NUM_THREADS']='2'
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
import torch
from torch import nn
from fit import score
DIFF=(6,7,8,11,14,15,16,27,32,34)
def records(folder):
    blob=folder/'experience.f32.gz'
    if blob.exists():
        with gzip.open(blob,'rb') as f:a=np.frombuffer(f.read(),dtype='<f4').reshape(-1,56)
    else:a=np.fromfile(blob.with_suffix(''),dtype='<f4').reshape(-1,56)
    if not np.isfinite(a).all():raise ValueError(str(folder))
    return a
def extract(folder,limit,seed):
    a=records(folder)
    k=np.flatnonzero((a[:-7,47]+21==a[7:,47])&(a[:-7,48]==a[7:,48])&(a[:-7,40]==0)&(a[:-7,41]==0)&(a[:-7,50]>0))
    if limit and len(k)>limit:k=np.sort(np.random.default_rng(seed).choice(k,limit,replace=False))
    x=np.empty((len(k),64),dtype=np.float32)
    x[:,:40]=a[k,:40]
    x[:,40]=a[k,54];x[:,41]=a[k,53]
    x[:,42]=np.minimum(1,a[k,44]/20.)
    x[:,43]=np.clip(a[k,52],0,10)/10
    for delta,base in [(1,44),(3,54)]:
        h=np.maximum(0,k-delta)
        ok=(a[h,47]+delta*3==a[k,47])&(a[h,48]==a[k,48])
        x[:,base:base+10]=(a[k][:,DIFF]-a[h][:,DIFF])*ok[:,None]
    y=np.column_stack([a[k+d,45]-a[k,45]>.25 for d in [1,3,7,3]]).astype(np.float32)
    # Exclude changes of role or active protection that precede a recorded loss.
    obs=np.ones_like(y)
    for d in range(3):
        m=a[k+d,49].astype(np.int32)
        censor=((m&(32|512))>0)|(a[k+d,40]>0)|(a[k+d,41]>0)
        obs[censor&(a[k+d,45]<=a[k,45]+.25),3]=0
    return x,y,obs,a[k,50],a[k,47]
def source(root,whitelist,validation,held):
    output=collections.defaultdict(list)
    for name in whitelist:
        f=root/name
        info=json.loads((f/'result.json').read_bytes())
        if info.get('kind')!='dev' or not info.get('audited') or info.get('practice') or not all(info['safety'].get(x) for x in ('removed','game_exited','save_unchanged')):raise ValueError(name)
        seed=info['request']['seed']
        part='test' if seed in held else 'validation' if seed in validation else 'training'
        output[part].append((f,seed,info['trace']))
    return output
def load(rows,tag,meta):
    pieces=[];counts=collections.Counter(seed for _,seed,_ in rows)
    for i,(f,seed,digest) in enumerate(rows):
        limit=int(52000/math.sqrt(counts[seed])) if tag=='training' else 62000
        x,y,obs,old,frame=extract(f,limit,seed+i)
        if not len(x):continue
        pieces.append((x,y,obs,old))
        meta.append(dict(name=f.name,seed=seed,part=tag,size=len(x),trace=digest,hits=int(y[:,1].sum())))
    data=[np.concatenate(z,axis=0) for z in zip(*pieces)]
    print(tag,len(rows),len(data[0]),data[1].mean(axis=0),flush=True)
    return data
def current(x,old,cal):
    prior=np.clip(old,.00001,.99999);logit=np.log(prior/(1-prior))
    z=np.column_stack((np.ones(len(x)),logit,x[:,32:40],x[:,0],x[:,4],x[:,6:12],x[:,14:18],
        x[:,20],x[:,25:30],x[:,41],x[:,40],x[:,42],x[:,32]*x[:,33],x[:,32]**2,x[:,34]**2,x[:,14]*x[:,16],np.maximum(0,x[:,14]-.65)*x[:,16]))
    residual=1/(1+np.exp(-(z@cal)))
    weight=np.where(x[:,43]>0,.85,.30)
    return weight*residual+(1-weight)*old
def train(args):
    random.seed(2423);np.random.seed(2423);torch.manual_seed(2423)
    torch.set_num_threads(2);torch.set_num_interop_threads(1)
    use='cuda' if torch.cuda.is_available() and torch.cuda.mem_get_info()[0]>2200000000 and not args.cpu else 'cpu'
    print('training device',use,flush=True)
    meta=[];splits=source(args.data,args.train,set(args.validation),set(args.test))
    if not all(splits[k] for k in ('training','test','validation')):raise ValueError('missing split')
    seen=[set(k[1] for k in splits[p]) for p in ('training','validation','test')]
    assert all(not (seen[i]&seen[j]) for i in range(3) for j in range(i))
    trainset=load(splits['training'],'training',meta)
    x,y,w=[torch.from_numpy(q).to(use) for q in trainset[:3]]
    del trainset
    valid=load(splits['validation'],'validation',meta)
    vx,vy,vw=[torch.from_numpy(q).to(use) for q in valid[:3]]
    model=nn.Sequential(nn.Linear(64,48),nn.ReLU(),nn.Linear(48,24),nn.ReLU(),nn.Linear(24,4)).to(use)
    optimizer=torch.optim.AdamW(model.parameters(),lr=.0045,weight_decay=.004)
    pt=torch.tensor([9.,5.,3.,4.5],device=use)
    wt=torch.tensor([.36,1.,.44,.75],device=use)
    history=[];best=1e6
    for epoch in range(1,args.epochs+1):
        model.train()
        ids=torch.randperm(len(x),device=use)
        for chunk in ids.split(4096):
            logits=model(x[chunk])
            loss=nn.functional.binary_cross_entropy_with_logits(logits,y[chunk],pos_weight=pt,weight=w[chunk]*wt)
            optimizer.zero_grad(set_to_none=True);loss.backward();optimizer.step()
        model.eval()
        with torch.no_grad():
            forecasts=model(vx)-pt.log()
            test=(nn.functional.binary_cross_entropy_with_logits(forecasts,vy,reduction='none')*vw).sum(0)/vw.sum(0)
            cost=float((test*wt).sum().item())
            history.append(dict(epoch=epoch,validation=test.cpu().tolist()))
            if cost<best:
                params={k:v.detach().clone() for k,v in model.state_dict().items()}
                best=cost;best_at=epoch
        if epoch%4==0:print(epoch,cost,best_at,flush=True)
        if epoch-best_at>7:break
    model.load_state_dict(params);model.eval()
    with torch.no_grad():
        z=model(vx)-pt.log()
    slope=torch.ones(4,device=use,requires_grad=True);shift=torch.zeros(4,device=use,requires_grad=True)
    cal=torch.optim.LBFGS([slope,shift],line_search_fn='strong_wolfe',max_iter=38)
    def evaluate():
        cal.zero_grad()
        q=nn.functional.binary_cross_entropy_with_logits(z*slope+shift,vy,weight=vw)
        q.backward();return q
    cal.step(evaluate)
    with torch.no_grad():
        model[4].weight.mul_(slope[:,None])
        model[4].bias.copy_((model[4].bias-pt.log())*slope+shift)
    test=load(splits['test'],'test',meta)
    coeff=np.array(json.loads(args.baseline.read_bytes())['coefficients'])
    def evaluate_split(ss):
        x,y,w,old=ss
        with torch.no_grad():pred=torch.sigmoid(model(torch.from_numpy(x).to(use))).cpu().numpy()
        metrics={}
        prior=current(x,old,coeff)
        metrics['old']=score(y[:,1],prior)
        for j,name in enumerate(['near','nine','extended','exposed']):
            mask=w[:,j]>0
            metrics[name]=score(y[mask,j],pred[mask,j])
        metrics['mix']=score(y[:,1],prior*.20+pred[:,1]*.8)
        metrics['exposure_base']=score(y[w[:,3]>0,3],prior[w[:,3]>0])
        return metrics,pred
    valid_metrics,_=evaluate_split(valid);test_metrics,preds=evaluate_split(test)
    args.out.mkdir(parents=True,exist_ok=True)
    log=dict(version=1,columns=64,history=history,best=best_at,seeds=sorted(set().union(*seen)),split=meta,validation=valid_metrics,test=test_metrics,
             calibration=dict(scale=slope.tolist(),offset=shift.tolist()),differences=DIFF)
    data=dict(version=1,dimensions=[64,48,24,4])
    for i,layer in enumerate([model[0],model[2],model[4]]):
        data['w'+str(i)]=[round(t,8) for t in layer.weight.flatten().tolist()]
        data['b'+str(i)]=[round(t,8) for t in layer.bias.flatten().tolist()]
    for f,p in [('forecast',data),('forecast_fit',log)]:
        (args.out/(f+'.json')).write_text(json.dumps(p,separators=(',',':'),allow_nan=False),encoding='utf8')
    sel=np.linspace(0,len(test[0])-1,250,dtype=int)
    (args.out/'forecast.fixture').write_text('\n'.join(json.dumps(dict(row=x.tolist(),out=t.tolist())) for x,t in zip(test[0][sel],preds[sel])),encoding='utf8')
    print('best epoch',best_at)
    for k,v in test_metrics.items():print(k,*(round(v[x],6) for x in ['auc','average_precision','brier','top_tenth']))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('data',type=Path);a.add_argument('out',type=Path);a.add_argument('baseline',type=Path)
    a.add_argument('--train',nargs='+',required=True);a.add_argument('--validation',nargs='+',type=int,required=True)
    a.add_argument('--test',nargs='+',type=int,required=True);a.add_argument('--cpu',action='store_true')
    a.add_argument('--epochs',type=int,default=34)
    train(a.parse_args())

