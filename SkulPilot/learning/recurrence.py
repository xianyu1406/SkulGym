"""Probability of a second nearby harmful contact by the same actor within 48 ticks.
The target is conditional on actions in historical sessions. It does not estimate
the causal damage prevented by moving away. No actor name or seed is a feature.
"""
from pathlib import Path
import argparse,json,collections
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
from motion import read
def samples(folder):
    x,n=read(folder)
    # Time-indexed observations of the same impact are accumulated in-game.
    a=x[(x[:,58]>=1)&(x[:,32]>0)]
    if not len(a):return []
    bins=collections.defaultdict(list)
    for j,q in enumerate(a):bins[(q[1],q[4])].append(j)
    rows=[]
    for index in bins.values():
        last=None;older=None;serial=0;interval=0
        for ix,k in enumerate(index):
            q=a[k];z=q[0]
            if q[36]>=len(n) or q[37]>=len(n) or q[59]>=len(n):continue
            dx=abs(q[8]-q[24]);dy=abs(q[9]-q[25]);d=q[58]
            kind=q[3]
            mode=n[int(q[37])]
            prev=a[last] if last is not None else None
            age=z-prev[0] if last is not None else 999
            close=age<85 and abs(prev[24]-q[24])<1.65 and abs(prev[25]-q[25])<1.85
            regular=close and abs(age-interval)<=3 and interval>=6
            drift=abs(q[24]-prev[24])+abs(q[25]-prev[25]) if close else 10
            repeated=close and abs(prev[58]-q[58])<=max(.5,.13*q[58])
            serial=serial+1 if close else 0
            interval=float(age) if close else 0
            # Actions and state immediately after contact. History never reads
            # forward in time. The following loop is used only to create targets.
            feat=[1,min(1,d/26),min(1,d*9/max(1,q[62])),min(1,dx/8),min(1,dy/4),
                  q[31],int(mode=='BasicAttack'),int(mode=='Skill'),q[40],q[17],int(kind==3),int(q[63]>0),
                  int(q[6]==0),int('(Clone)' in n[int(q[59])]),int(q[50]>q[48]),min(1,q[33]/15),
                  int(age<=48),int(close),int(close and 20<=age<=35),int(dx>3.5 and dy<1.4),
                  int(q[63]==0 and q[50]<=q[48]),min(1,abs(q[26])/8),min(1,abs(q[27])/15),int(q[11]==0),
                  min(1,serial/4),int(regular),max(0,1-drift/.6),int(repeated),
                  int(drift<.35 and 15<=age<=38),int(drift<.35 and q[31]>0),int(drift<.35 and q[63]==0),
                  int(drift<.4 and repeated and q[31]>0),int(kind==3 and d>10),int(q[21]==0),
                  min(1,q[32]/max(1,q[62])),min(1,q[62]/350)]
            y=0;loss=0
            for j in index[ix+1:]:
                after=a[j]
                if after[0]-z>48:break
                if after[0]-z>=4 and abs(after[24]-q[24])<2.15 and abs(after[25]-q[25])<2.25:
                    y=1;loss+=after[58]
            y=int(loss>=max(3,.027*q[62]))
            rows.append((feat,y,float(loss),int(z)))
            last=k
    return rows
def logistic(z):return 1/(1+np.exp(-np.clip(z,-40,40)))
def fit(x,y):
    theta=np.zeros(x.shape[1])
    lam=np.eye(x.shape[1])*6;lam[0,0]=0
    for i in range(40):
        p=logistic(x@theta)
        hessian=x.T@(x*(p*(1-p))[:,None])+lam
        step=np.linalg.solve(hessian,x.T@(p-y)+lam@theta)
        theta-=step
        if np.max(np.abs(step))<1e-7:break
    return theta
def evaluate(y,p,loss):
    order=np.argsort(-p,kind='stable')
    tp=y[order].cumsum();fp=(1-y[order]).cumsum()
    ends=np.r_[np.where(np.diff(p[order]))[0],len(y)-1]
    tpr=np.r_[0,tp[ends]/tp[-1]];fpr=np.r_[0,fp[ends]/fp[-1]]
    thresholds={}
    for threshold in [.15,.20,.25,.30,.35,.40,.45,.50,.60]:
        covered=p>=threshold
        if not np.sum(covered):continue
        thresholds[str(threshold)]=dict(fraction=float(covered.mean()),precision=float(y[covered].mean()),
              recall=float(y[covered].sum()/y.sum()),loss_fraction=float(loss[covered].sum()/loss.sum()))
    return dict(n=int(len(y)),positive=int(y.sum()),base=float(y.mean()),auc=float(np.trapezoid(tpr,fpr)),
        average_precision=float((np.diff(tpr)*tp[ends]/(ends+1)).sum()),brier=float(np.mean((p-y)**2)),levels=thresholds)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('runs',type=Path);parser.add_argument('out',type=Path)
    parser.add_argument('names',nargs='+')
    parser.add_argument('--test',type=int,nargs='+',required=True)
    a=parser.parse_args()
    entries=[];logs=[]
    for name in a.names:
        folder=a.runs/name
        info=json.loads((folder/'result.json').read_bytes())
        if info['kind']!='dev' or info['practice'] or not info.get('audited') or info['status']=='error':raise ValueError(name)
        seed=info['request']['seed']
        s=samples(folder)
        logs.append(dict(name=name,size=len(s),seed=seed,trace=info['trace'],holdout=seed in a.test))
        entries.extend([(*v,seed,name) for v in s])
    x,y,cost,frame,g,names=map(np.asarray,zip(*entries))
    x=x.astype(float);train=~np.isin(g,a.test)
    theta=fit(x[train],y[train]);p=logistic(x@theta)
    estimate=evaluate(y[~train],p[~train],cost[~train])
    print('train',sum(train),'test',len(y)-sum(train));print(estimate)
    a.out.mkdir(exist_ok=True,parents=True)
    for tag,body in [('recurrence',dict(coefficients=theta.tolist())),
                     ('recurrence_fit',dict(train=evaluate(y[train],p[train],cost[train]),test=estimate,seeds=sorted(set(map(int,g))),files=logs))]:
        (a.out/(tag+'.json')).write_text(json.dumps(body,indent=1,allow_nan=False),encoding='utf8')
    with (a.out/'recurrence_by_event.tsv').open('w',encoding='utf8') as f:
        for label,t,r,actual,amt,part in zip(names,frame,p,y,cost,train):
            f.write(f'{label}\t{int(t)}\t{float(r):.5f}\t{int(actual)}\t{float(amt):.1f}\t{int(part)}\n')
if __name__=='__main__':main()

