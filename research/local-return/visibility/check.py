"""Offline review from anonymous summary units. Requires NumPy and Python 3.11+."""
import sys,os
for name in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[name]='1'
from pathlib import Path
import json,csv,hashlib,math,subprocess
import numpy as np
from collections import Counter
from statistics import mean
d=Path(__file__).resolve().parent
read=lambda k:json.loads((d/k).read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def require(q,s):
    if not q:raise ValueError(s)
def check():
    require(__debug__,'run without -O')
    sys.path[:0]=[str(d/'modules'),str(d.parent/'replication')]
    import horizon_masks as hm,censored_score as cs,motion_core as mc,motion_recheck as mr
    from label_audit import pack
    from paired_axes import summarize
    hm.tests();cs.tests();mc.tests();mr.cases()
    counts=read('horizons/units.json')
    results=pack(counts);known=read('horizons/统计.json')
    require(results==known,'window aggregation')
    v=results['validation']['all']
    require(v['events']['n']==814 and v['types']['common']['events']==672 and v['types']['absent']['events']==117,'coverage')
    require(v['types']['observed_positive']['ending']==8 and v['types']['absent']['ending']==1,'terminal coverage')
    r=read('unqueried/评分边界.json')
    with (d/'unqueried/起点得分.csv').open(encoding='utf-8-sig',newline='')as f:rows=list(csv.DictReader(f))
    for label,region in r['regions'].items():
        s=[t for t in rows if t['key']==label]
        for field in ('windows','observed','pos','high','joint'):require(sum(int(t[field])for t in s)==region[field],field)
        for field in ('nll','brier','rate','average'):require(math.isclose(mean(float(t[field])for t in s),region[field],abs_tol=1e-10),field)
    require(sum(q['n']for q in r['missed'].values())==v['types']['absent']['events'],'total')
    trial=read('training/配对估计.json');cfg=read('training/risk_selection.json')
    require(sha(d/'modules/risk_selection.py')==read('training/训练核验.json')['program'],'training program')
    require(sha(d.parent/'replication/learning.py')==cfg['kernel'],'numeric code')
    require(cfg['draws']==trial['order']and len(set(trial['order']))==12,'draws')
    with (d/'training/逐模型损失.csv').open(encoding='utf-8-sig',newline='')as f:rows=list(csv.DictReader(f))
    require(len(rows)==3456,'score rows')
    for region,record in trial['comparison'].items():
        here=[r for r in rows if r['group']==region]
        cases=sorted({r['case']for r in here});require(len(cases)==24,'validation units')
        for metric in ('nll','brier'):
            mats={k:np.full((12,24),np.nan)for k in 'APB'}
            for v0 in here:
                j=cfg['draws'].index(int(v0['seed']));i=cases.index(v0['case']);m=mats[v0['arm']]
                require(np.isnan(m[j,i]),'duplicate trial')
                m[j,i]=float(v0[metric])
            for key in ['B-A','P-A','B-P']:
                l,r0=key.split('-')
                e=summarize(mats[l]-mats[r0],draws=10000,seed=381719)
                old=record[metric]['differences'][key]
                for field,val in e.items():require(np.allclose(val,old[field],atol=1e-12,rtol=1e-8),'matched scores')
    movement=read('movement/历史汇总.json')['groups']['historical/full']['windows']['180']
    require(movement['low']['n']==907 and movement['low']['positive']==79 and movement['low']['first']['positive']==8,'navigation summary')
    additional=read('movement/追加核验.json')
    for k,q in additional.items():
        require(mr.pair_assessment(q['arms'])==q['paired'],'motion unit union')
    require(additional['180']['paired']['n']==3,'independent volume')
    print('PASS fixed reports. 24 early origins, 814 harm increments, 3456 score entries and 3 matched navigation units.')
if __name__=='__main__':check()
