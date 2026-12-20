"""Fit small regularised residual risk estimates on live gameplay. No map or enemy IDs."""
from pathlib import Path
import argparse,math,os,json,hashlib,gzip
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit,logit
def avg_precision(y,p):
    ids=np.argsort(-p,kind='stable')
    ends=np.r_[np.where(p[ids][:-1]!=p[ids][1:])[0],len(ids)-1]
    tp=np.cumsum(y[ids])[ends];fp=ends+1-tp;recall=np.r_[0,tp/tp[-1]]
    return float(np.trapezoid(recall,np.r_[0,fp/fp[-1]])),float((np.diff(recall)*tp/(ends+1)).sum())
def metrics(y,p):
    auc,ap=avg_precision(y,p)
    return dict(n=len(y),hits=int(y.sum()),prevalence=float(y.mean()),estimate=float(p.mean()),auc=auc,ap=ap,
                brier=float(np.square(y-p).mean()),top=float(y[np.argsort(-p)[:len(y)//10]].mean()))
def collect(root,run):
    folder=root/run
    result=json.loads((folder/'result.json').read_text(encoding='utf8'))
    assert result['kind']=='dev' and result['audited'] and not result['practice']
    file=folder/'experience.f32'
    if file.exists():
        raw=np.fromfile(file,'<f4').reshape(-1,56)
    else:
        with gzip.open(file.with_suffix('.f32.gz'),'rb') as f:
            raw=np.frombuffer(f.read(),'<f4').reshape(-1,56)
    now=raw[:-3];end=raw[3:]
    # First subsequent 9-frame window. Timing excludes map transitions, cutscenes, invulnerability.
    keep=(now[:,47]+9==end[:,47]) & (now[:,48]==end[:,48]) & (now[:,40]+now[:,41]==0) & (now[:,50]>0)
    active=now[keep].astype(float)
    labels=(end[keep,45]>active[:,45]+.25).astype(float)
    old=active[:,50]
    c=active
    x=np.column_stack([np.ones(len(c)),logit(np.clip(old,1e-5,1-1e-5)),c[:,32:40],c[:,0],c[:,4],
        c[:,6:12],c[:,14:18],c[:,20],c[:,25:30],c[:,53],c[:,54],np.minimum(1,c[:,44]/20),
        c[:,32]*c[:,33],c[:,32]**2,c[:,34]**2,c[:,14]*c[:,16],np.maximum(0,c[:,14]-.65)*c[:,16]])
    return x,labels,old,result['request']['seed']
def fit(a,y,l=12):
    def objective(w):
        z=a@w
        penalty=w.copy();penalty[0]=0
        return np.sum(np.logaddexp(0,z)-y*z)+l/2*penalty@penalty,a.T@(expit(z)-y)+l*penalty
    result=minimize(objective,np.zeros(a.shape[1]),method='L-BFGS-B',jac=True,options={'maxiter':300,'ftol':1e-10})
    if not result.success:raise RuntimeError(str(result.message))
    return result.x
def batch(root,runs):
    rows=[collect(root,s) for s in runs]
    return (*[np.concatenate(v,axis=0) for v in list(zip(*rows))[:3]],set(x[3] for x in rows))
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('root',type=Path);ap.add_argument('out',type=Path)
    ap.add_argument('--train',nargs='+',required=True);ap.add_argument('--test',nargs='+',required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    a,y,p,training=batch(args.root,args.train)
    x,t,b,testing=batch(args.root,args.test)
    if training&testing:raise ValueError('seed overlap')
    w=fit(a,y)
    report=dict(train=args.train,test=args.test,features=len(w),training=metrics(y,expit(a@w)),original=metrics(t,b),updated=metrics(t,expit(x@w)))
    print(json.dumps(report,indent=1))
    (args.out/'adapt.json').write_text(json.dumps(dict(coefficients=w.tolist())),encoding='utf8')
    (args.out/'adapt_fit.json').write_text(json.dumps(report,indent=1),encoding='utf8')
if __name__=='__main__':main()
