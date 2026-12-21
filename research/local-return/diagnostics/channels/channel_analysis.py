"""Audit read dependencies and the score part of previously reached branches.
All newer scores are projected onto the original policy's held observations.
A local decision test is not a counterfactual action or reward.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
from collections import Counter
from statistics import mean,median
import json,gzip,hashlib,csv,io,sys
import numpy as np
read=lambda f:json.loads(f.read_bytes())
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
def check(test,msg):
    if not test:raise ValueError(msg)
def regate(c,action,left,right,shield):
    # Excludes non-score prerequisites which hold on the observed direct proposal.
    need=c>=np.float32(.085)
    dash=(action&32)>0;switch=(action&512)>0
    check(np.all(dash!=switch),'direct bid type')
    return need&np.where(dash,((shield<6)|(c>np.float32(.185)))&((c>np.float32(.17))|(np.minimum(left,right)<c*np.float32(.68))),c>np.float32(.14))
def calculate(d):
    registration=read(d/'channel_protocol.json')
    for name in ('SkillChoice.cs','Exchange.cs'):check(sha(d/name)==registration['files'][name],'changed '+name)
    check(sha(d/'skills.json')==registration['model'],'skill parameters')
    packets=read(d/'通道暴露.json');examples=read(d/'已提出的防守.json')
    original=read(d/'summary.json')
    a=np.frombuffer(gzip.decompress((d/'validation.f32.gz').read_bytes()),'<f4').reshape(-1,26)
    g=np.frombuffer(gzip.decompress((d/'同帧字段.f32.gz').read_bytes()),'<f4').reshape(-1,10)
    check(len(a)==original['windows']and np.array_equal(a[:,:2],g[:,:2])and np.isfinite(g).all(),'input match')
    f=read(d/'组件测试.json')
    check(f['names']==90 and f['ordered_pairs']==8010 and f['changed'][:2]==[0,0]and min(f['changed'][2:])>0,'numerical test')
    check(f['accept']==[True,False]and len(f['held'])==sum(z['non_starter']for z in packets),'paired observations')
    q=a[:,11];legacy=a[:,12];ready=g[:,2].astype('i4');side=g[:,5]>=0;direct=g[:,7]>0
    check(np.array_equal(side,g[:,6]>=0)and np.all(q[side]>=np.float32(.085)),'exposed boundary')
    check(np.all(side[direct])and np.array_equal(a[:,13],(ready&1)!=0),'lateral evidence')
    check(len(examples)==int(direct.sum())==sum(r['direct_evaluable']for r in packets),'proposal count')
    for k,r in zip(np.flatnonzero(direct),examples,strict=True):
        check((r['episode'],r['frame'])==tuple(g[k,:2])and r['source']==g[k,7]and r['retained']==g[k,9],'proposal')
    action=g[direct,7].astype('i4');args=(action,g[direct,5],g[direct,6],g[direct,4])
    check(regate(q[direct],*args).all(),'original proposal gate missed')
    output={k:sum(v[k]for v in packets)for k in packets[0]if type(packets[0][k])is int and k!='episode'}
    check(output['both_ready']==np.count_nonzero((ready&12)==12)and output['sides']==np.count_nonzero(side),'exposure')
    check(output['skill_choices']>=output['preferred_B'],'choice count')
    reports=[];effects={};horizons={}
    for i,name in enumerate(('original','uniform','opportunity')):
        s=a[:,14+4*i:18+4*i]
        for j,section in enumerate(('first3','all','last21','exposure9')):
            valid=a[:,6+j]==1
            nll=[]
            for episode in range(1,25):
                sub=(a[:,0]==episode)&valid
                if not sub.any():continue
                p=s[sub,j].astype('f8');y=a[sub,2+j].astype('f8')
                nll.append(float(-np.log(np.clip(np.where(y,p,1-p),1e-7,1)).mean()))
            v=mean(nll)
            check(abs(v-original['curves'][section][name]['nll'])<1e-9,'horizon '+section)
            horizons.setdefault(section,dict(n=int(valid.sum()),conditions=len(nll)))[name]=v
        calc=np.float32(.2)*legacy+np.float32(.8)*s[:,1]
        if i==0:
            check(np.max(np.abs(calc-q))<2e-5 and regate(calc[direct],*args).all(),'original output control')
            continue
        low=q>=.085;new=calc>=.085;cross=(low!=new)|((q>.17)!=(calc>.17))
        check(int(cross.sum())==original['crosses'][name]['threshold'],'cross validation')
        ok=regate(calc[direct],*args);down=low&~new
        rates=[];loss_cases=[];occupied=0
        focused=np.flatnonzero(direct)
        for j in range(1,25):
            current=(a[direct,0]==j)
            if current.any():
                rates.append(float((~ok[current]).mean()))
                if not ok[current].all():loss_cases.append(j)
        for row,k,retained in zip(examples,focused,ok,strict=True):
            proposed=int(g[k,7])
            reports.append(dict(episode=int(a[k,0]),frame=int(a[k,1]),variant=name,old=float(q[k]),new=float(calc[k]),
                 proposal=proposed,role='dash'if(proposed&32)else'swap',same_tick=int(g[k,9]),pass_score=bool(retained),
                 below_entry=bool(calc[k]<.085),observed_hurt=bool(a[k,3])))
        effects[name]=dict(either=int(cross.sum()),up=int((~low&new).sum()),down=int(down.sum()),
             threshold_090=int(((q>=.09)!=(calc>=.09)).sum()),threshold_140=int(((q>.14)!=(calc>.14)).sum()),
             threshold_185=int(((q>.185)!=(calc>.185)).sum()),evaluated_sides_at_decline=int((side&down).sum()),
             already_direct_at_decline=int((direct&down).sum()),risk_branch_lost=int((~ok).sum()),retained=int(ok.sum()),
             lost_dash=int(np.count_nonzero((~ok)&((action&32)>0))),lost_swap=int(np.count_nonzero((~ok)&((action&512)>0))),
             eligible_episodes=len(rates),episode_weighted=mean(rates),affected=loss_cases)
    return dict(summary=output,conditional=effects,horizons=horizons,synthetic=f),reports
def tests():
    x=np.array([.085,.084999,.17,.1701,.185,.186,.14,.141],dtype='f4')
    proposed=np.array([32]*6+[512,512])
    side=np.array([0.,0.,.2,.2,0.,0.,.14,.14],dtype='f4')
    out=regate(x,proposed,side,side,np.array([0,0,0,0,9,9,0,0]))
    check(out.tolist()==[True,False,False,True,False,True,False,True],'boundary behavior')
    print('PASS direct decision threshold boundary tests')
if __name__=='__main__':
    tests()
    d=Path(__file__).resolve().parent;results,rows=calculate(d)
    f=io.StringIO(newline='');w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    for name,body in [('通道统计.json',json.dumps(results,indent=1,allow_nan=False,sort_keys=True).encode()),('局部建议复核.csv',f.getvalue().encode('utf-8-sig'))]:
        p=d/name
        if not p.exists():p.write_bytes(body)
        check(p.read_bytes()==body,name)
    print('PASS',results['summary']['direct_evaluable'],results['conditional'])
