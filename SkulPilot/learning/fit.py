"""Small risk network for a short horizon. Train/validation/test are separated by run seed."""
from __future__ import annotations
from pathlib import Path
import argparse,os,sys,json,random,time,copy,hashlib
import numpy as np
import torch
from torch import nn
from extract import CASES,FEATURES
VALID=('n13i','n14bd')
TEST=('n14aw','n13z')
def load_data(root):
    batches={x:[] for x in ('train','validation','test')};keys=set();table=[]
    for case in CASES:
        ident=case.split('/')[0]
        file=root/(case.replace('/','_')+'.npz')
        a=np.load(file)
        seed=int(a['seed'])
        if seed in keys:raise ValueError('leakage between run seeds')
        keys.add(seed)
        phase='test' if ident in TEST else 'validation' if ident in VALID else 'train'
        x=a['x'];y=a['y']
        batches[phase].append((x,y))
        info=json.loads(file.with_suffix('.json').read_text(encoding='utf8'))
        table.append(dict(case=case,seed=seed,split=phase,samples=len(y),positive=int(y.sum()),frames=info['observations'],sha256=info['sha256']))
    return {key:tuple(np.concatenate(col,axis=0) for col in zip(*rows)) for key,rows in batches.items()},table
def score(y,p):
    y=y.astype(float);p=np.clip(p.astype(float),1e-7,1-1e-7)
    idx=np.argsort(-p,kind='stable')
    labels=y[idx]
    ends=np.r_[np.flatnonzero(p[idx][:-1]!=p[idx][1:]),len(y)-1]
    tp=np.cumsum(labels)[ends]
    fp=ends+1-tp
    recall=np.r_[0.,tp/tp[-1]];fpr=np.r_[0.,fp/fp[-1]]
    decile=float(np.mean(labels[:len(y)//10]))
    return dict(n=len(y),positives=int(y.sum()),rate=float(np.mean(y)),estimated_rate=float(np.mean(p)),
                auc=float(np.trapezoid(recall,fpr)),average_precision=float((np.diff(recall)*(tp/(ends+1))).sum()),
                brier=float(np.mean((p-y)**2)),log_loss=float(np.mean(-y*np.log(p)-(1-y)*np.log(1-p))),
                top_tenth=decile,lift=decile/float(np.mean(y)))
def main():
    pa=argparse.ArgumentParser()
    pa.add_argument('training',type=Path);pa.add_argument('output',type=Path)
    args=pa.parse_args();out=args.output;out.mkdir(exist_ok=True,parents=True)
    start=time.monotonic();random.seed(3912);np.random.seed(3912);torch.manual_seed(3912)
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    arrays,rows=load_data(args.training)
    (tx,ty),(vx,vy),(hx,hy)=[tuple(map(torch.from_numpy,arrays[k])) for k in ('train','validation','test')]
    net=nn.Sequential(nn.Linear(tx.size(1),32),nn.ReLU(),nn.Linear(32,16),nn.ReLU(),nn.Linear(16,1))
    opt=torch.optim.AdamW(net.parameters(),lr=.004,weight_decay=.005)
    pos=8.
    loss=nn.BCEWithLogitsLoss(pos_weight=torch.tensor(pos))
    best=1e9;champ=None;history=[];chosen=0
    for epoch in range(1,29):
        net.train();ids=torch.randperm(len(tx))
        for b in ids.split(2048):
            l=loss(net(tx[b]).flatten(),ty[b])
            opt.zero_grad(set_to_none=True);l.backward();opt.step()
        net.eval()
        with torch.no_grad():
            z=net(vx).flatten()-np.log(pos)
            v=nn.functional.binary_cross_entropy_with_logits(z,vy).item()
            history.append(dict(epoch=epoch,validation_logloss=v))
            if v<best:
                best=v;champ=copy.deepcopy(net.state_dict());chosen=epoch
        if epoch%4==0:print(epoch,round(v,6),flush=True)
    net.load_state_dict(champ);net.eval()
    with torch.no_grad():z=net(vx).flatten()
    slope=torch.tensor(1.,requires_grad=True);offset=torch.tensor(-np.log(pos),dtype=torch.float32,requires_grad=True)
    calibrator=torch.optim.LBFGS([slope,offset],line_search_fn='strong_wolfe',max_iter=55)
    def closure():
        calibrator.zero_grad()
        val=nn.functional.binary_cross_entropy_with_logits(z*slope+offset,vy)
        val.backward();return val
    calibrator.step(closure)
    with torch.no_grad():
        net[-1].weight.mul_(slope)
        net[-1].bias.mul_(slope).add_(offset)
    report=dict(split=rows,features=FEATURES,objective='observed increase of total damage taken within 10 physics frames',history=history,chosen=chosen,torch=str(torch.__version__),seed=3912)
    with torch.no_grad():
        stats={}
        for key,(x,y) in arrays.items():
            pred=torch.sigmoid(net(torch.from_numpy(x))).numpy().ravel()
            # Baseline is a purely geometric danger ranking, thresholds not fitted to test.
            proxy=np.maximum(x[:,7],x[:,15]*x[:,16])
            stats[key]=dict(model=score(y,pred),geometry=score(y,proxy)['auc'],constant_brier=float(np.mean((y-np.mean(arrays['train'][1]))**2)))
            print(key,stats[key],flush=True)
        fixture=hx[::max(1,len(hx)//64)][:64]
        report.update(metrics=stats,seconds=time.monotonic()-start)
        model={'version':1,'dimensions':[len(FEATURES),32,16,1]}
        for j,layer in enumerate((net[0],net[2],net[4])):
            model['w'+str(j)]=layer.weight.flatten().tolist();model['b'+str(j)]=layer.bias.flatten().tolist()
        path=out/'risk.json';path.write_text(json.dumps(model,separators=(',',':'),allow_nan=False),encoding='utf8')
        report['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        (out/'fit.json').write_text(json.dumps(report,indent=1,ensure_ascii=False),encoding='utf8')
        (out/'risk-fixture.json').write_text(json.dumps(dict(x=fixture.tolist(),p=torch.sigmoid(net(fixture)).flatten().tolist())),encoding='utf8')
if __name__=='__main__':main()
