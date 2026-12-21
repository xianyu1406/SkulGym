"""Gate vs weights on the same recorded risk scores. No action is applied."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from pathlib import Path
from statistics import mean
from collections import Counter
from dataclasses import asdict
import gzip,json,hashlib,math,random,sys
import numpy as np
from review_budget import match,calibration,online,Cut,check
from review_eval import event_candidates
from continuation import thresholds,stream,tests
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
def diff(seq,case_ids):
    rng=random.Random(90717)
    boot=sorted(sum(rng.choices(seq,k=len(seq)))/len(seq)for _ in range(10000))
    return dict(average=mean(seq),sum=sum(seq),n=len(seq),increased=sum(x>0 for x in seq),decreased=sum(x<0 for x in seq),
        interval=[boot[249],boot[9749]]if min(seq)!=max(seq)else None,
        without_index=mean(x for k,x in zip(case_ids,seq)if k!='s007'))
def cross(input,field,case_ids):
    sets={k:[row[field]for row in group] for k,group in input.items()}
    x=list(zip(sets['fixed/original'],sets['fixed/uniform'],sets['dynamic/original'],sets['dynamic/uniform'],strict=True))
    return {name:diff(val,case_ids)for name,val in dict(gate_original=[g-a for a,w,g,j in x],
        gate_uniform=[j-w for a,w,g,j in x],weight_fixed=[w-a for a,w,g,j in x],weight_dynamic=[j-g for a,w,g,j in x],
        gate=[(g-a+j-w)/2 for a,w,g,j in x],weight=[(w-a+j-g)/2 for a,w,g,j in x],
        interaction=[j-g-w+a for a,w,g,j in x],joint=[j-a for a,w,g,j in x]).items()}
def compute(d):
    record=read(d/'代价复核.json')
    check(record['protocol']==sha(d/'continuation_gate.json')and sha(d/'历史分数.npz')==record['data'],'bound input')
    plan=read(d/'continuation_gate.json')
    check(plan['inputs']==sha(d/'候选窗口.json.gz')and plan['prior']==sha(d/'性能与界限.json')and plan['cut']==sha(d/'阈值.json'),'previous study')
    cfg=read(d/'review_budget.json');cuts=read(d/'阈值.json')['scores']
    levels={}
    with np.load(d/'历史分数.npz',allow_pickle=False)as z:
        for arm in z.files:
            v=z[arm].tolist();check(len(v)==331454,'sample size')
            levels[arm]=thresholds(v,100)
            for b in (25,50,100):
                check(asdict(calibration(v,b))==cuts[arm][str(b)],'initial arm changed')
            for t in (1,15,25,50,100):
                manual=math.fsum(max(k,levels[arm][t-1])for k in v)/len(v)
                check(abs(manual-levels[arm][t])<1.e-10,'incorrect continuation')
    traces=json.loads(gzip.decompress((d/'候选窗口.json.gz').read_bytes()));ids=[t['key']for t in traces]
    check(len(set(ids))==len(ids)==24,'independent sessions')
    control=read(d/'性能与界限.json');data={};details={}
    for block in (50,25,100):
        for lead in (3,1):
            code=f'{block}/{lead}';frame={}
            for rule in ('fixed','dynamic'):
                for k,s in levels.items():
                    name=rule+'/'+k;values=[];per=[]
                    for q in traces:
                        eligible=event_candidates(q,lead,cfg['maximum_lead'])
                        score=q['scores'][k]
                        selected=stream(score,s[:block+1])if rule=='dynamic'else online(score,block,Cut(**cuts[k][str(block)]))
                        unique={y//block for y in selected}
                        check(len(unique)==len(selected)and all(j in unique for j in range(len(score)//block)),'capacity')
                        pairs=match(eligible,selected)
                        total=sum(score[i]for i in selected)
                        count=(len(score)+block-1)//block
                        by_case=dict(case=q['key'],count=len(selected),blocks=count,covered=len(pairs),terminal=sum(q['link'][evt]['end']for _,evt in pairs),
                            paid_final=sum(i%block==block-1 for i in selected),
                            score=total,score_per_block=total/max(1,count))
                        values.append(by_case)
                        per.append(dict(**by_case,issued=[q['t'][i]for i in selected],matched=[[q['t'][i],q['link'][evt]['t']]for i,evt in pairs]))
                    frame[name]=values;details[code+'_'+name]=per
            r={};peak=control[code]['limits']['maximum']
            for k,vals in frame.items():
                r[k]={key:sum(v[key]for v in vals)for key in ('count','blocks','covered','terminal','paid_final','score')}
                r[k]['mean_per_slot']=r[k]['score']/r[k]['blocks']
                r[k]['episodes']=sum(v['covered']>0 for v in vals)
                check(r[k]['covered']<=peak,'ceiling')
                if k.startswith('fixed/'):
                    prior=control[code]['online'][k.split('/')[1]]
                    check(all(prior[m]==r[k][m]for m in ('count','covered','terminal')),'frozen comparator')
            data[code]=dict(arms=r,events=cross(frame,'covered',ids),score=cross(frame,'score_per_block',ids),
                capacity=control[code]['limits'])
    return dict(levels=levels,results=data),details
def main(d):
    tests();m,b=compute(d)
    for f,s in [('决策层复核.json',m),('逐次告警.json',b)]:
        out=d/f
        raw=json.dumps(s,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=1)+'\n'
        if not out.exists():out.write_bytes(raw.encode('utf8'))
        check(out.read_text(encoding='utf8')==raw,'changed '+f)
    for k,v in m['results'].items():
        s=v['events']['gate_original']
        print('PASS',k,[v['arms'][name]['covered']for name in ['fixed/original','fixed/uniform','dynamic/original','dynamic/uniform','dynamic/geometry']],s)
if __name__=='__main__':main(Path(__file__).resolve().parent)
