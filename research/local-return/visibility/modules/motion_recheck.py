"""Compare limited displacement against existing damage as a competing explanation.
Retrospective, strictly observational. No title-specific action or geometry rules here.
"""
from motion_core import *
from pathlib import Path
import json,hashlib,sys,gzip
from statistics import mean
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def audit(items):
    results={};runs=defaultdict(lambda:defaultdict(list));first_joint=[];prev={};checks=Counter()
    for r in items:
        unit=r['unit'];k=r['bucket']
        if r['first']:prev[unit]=False
        require(unit in prev,'spell without start')
        if r['prior_hurt']and not prev[unit]:
            first_joint.append(r);prev[unit]=True
        if r['first']and r['prior_hurt']and r['future']is not None:
            runs[unit][k].append(int(r['future']))
    for k in ('low','moved','middle'):
        active=[r for r in items if r['bucket']==k]
        first=[r for r in active if r['first']]
        results[k]=dict(all=summarise(active),start=summarise(first),prior=summarise([r for r in active if r['prior_hurt']]),
            first_prior=summarise([r for r in first if r['prior_hurt']]),first_uninjured=summarise([r for r in first if not r['prior_hurt']]),
            first_meeting=summarise([r for r in first_joint if r['bucket']==k]))
        # Retrospective concentration: drop the one or two most affected starts.
        # This changes the target and is deliberately not the main estimate.
        risk=Counter(r['unit']for r in active if r['future']is True)
        priority=sorted(risk,key=lambda i:(-risk[i],i))
        results[k]['top']=[dict(key=q,n=risk[q])for q in priority[:3]]
        for m in (1,2):
            drop=set(priority[:m]);rest=[q for q in active if q['unit']not in drop]
            results[k]['sensitivity'+str(m)]=dict(all=summarise(rest),first_prior=summarise([q for q in rest if q['first']and q['prior_hurt']]))
    results['difference']={k:mean(w['low'])-mean(w['moved'])for k,w in runs.items()if w['low']and w['moved']}
    return results
def pair_assessment(records):
    shared=defaultdict(list)
    for tag in ('ice01','shield01'):
        for case,value in records[tag]['difference'].items():shared[case].append(value)
    per={k:mean(z)for k,z in shared.items()}
    return dict(n=len(shared),both=sum(len(v)==2 for v in shared.values()),by_seed=per,
        mean=mean(per.values())if per else None,confirmed_minimum=len(per)>=20 and all(bool(records[k]['difference'])for k in ('ice01','shield01')))
def process(d):
    cfg=read(d/'motion_audit.json');extra=read(d/'motion_recheck.json')
    require(sha(d/'motion_audit.json')==extra['parent']and sha(d/'motion_core.py')==extra['observer'],'plan')
    items=read(d/'追加登记.json')
    require(len(items['rows'])==300 and len({v['name']for v in items['rows']})==300,'missing archive')
    require(sha(d/'motion_recheck.json')==items['registration'],'registration')
    H=[cfg['horizon'],*cfg['sensitivity']]
    out={};data={str(h):defaultdict(list)for h in H};sets=defaultdict(set)
    for r in items['rows']:
        p=d/'追加网格'/(r['name']+'.npz')
        require(p.resolve().is_relative_to(d)and sha(p)==r['projection'],'data')
        with np.load(p,allow_pickle=False)as box:q={k:box[k]for k in box.files}
        arm=r['arm_code'];sets[arm].add(r['case'])
        for h in H:
            v=outcomes(q,cfg,h)
            for x in v:x.update(unit=r['case'],arm=arm)
            data[str(h)][arm].extend(v)
    require(all(len(s)==100 for s in sets.values())and sets['ice01']==sets['shield01'],'starts')
    for h,z in data.items():
        groups={k:audit(v)for k,v in z.items()}
        out[h]=dict(arms=groups,paired=pair_assessment(groups))
        print('PASS',h,'primary',out[h]['paired']['n'],'usable starts')
    return out
def cases():
    sample=dict(room=1,layout='abc',sign=1,bucket='low',first=True,unit='x',reason='full',future=True,prior_hurt=False,amount=1,
         historical_checks=0,cleared=True,vertical=0,observed_queries=None)
    rows=[sample,dict(sample,first=False,prior_hurt=True),dict(sample,first=False,prior_hurt=True),
        dict(sample,first=True,prior_hurt=True),dict(sample,bucket='moved',prior_hurt=True,future=False,amount=0)]
    z=audit(rows)
    assert z['low']['first_meeting']['n']==2 and z['low']['first_prior']['n']==1
    assert z['difference']=={'x':1}
    a={'ice01':{'difference':{'case1':1,'case2':1}},'shield01':{'difference':{'case1':-1}}}
    u=pair_assessment(a)
    assert u['n']==2 and u['both']==1 and u['mean']==.5 and not u['confirmed_minimum']
    print('PASS paired unit aggregation and contiguous periods with repeated injury')
if __name__=='__main__':
    tests();cases()
    d=Path(__file__).resolve().parent
    info=process(d);file=d/'追加核验.json'
    if not file.exists():file.write_text(json.dumps(info,allow_nan=False,sort_keys=True,ensure_ascii=False,indent=1)+'\n',encoding='utf8',newline='\n')
    require(info==read(file),'reconstruction')
    print('PASS overlap-aware secondary control')
