"""Independent, direct per-event audit. No calls to the vectorized mask code.
Use only previously sealed observations, with no simulation and no filling unknowns.
"""
from pathlib import Path
from collections import Counter
import json,hashlib,sys,math
import numpy as np
def verify(flag,msg):
    if not flag:raise ValueError(msg)
def count_event(y,t,pos):
    """Evidence is checked backwards at each event, sparse windows forwards."""
    stamps=y['f'];origin=y['eligible'];zone=y['world'];harm=y['taken'];live=y['live']
    labels=[]
    for j in range(t-1,max(-1,t-10),-1):
        if not (live[t]or y['terminal'][t]) or not live[j]or zone[j]!=zone[t]or harm[j+1]<harm[j]:break
        label='absent'
        if y['exposed'][j]and y['forecast'][j]>=0:
            label='different_stride'
            if j in pos and origin[pos[j]]:
                label='observed_positive'
                if all(h in pos and zone[h]==zone[j]for h in range(j+3,j+10,3)):
                    label='shorter'
                    if all(h in pos and zone[h]==zone[j]for h in range(j+12,j+22,3)):label='common'
        labels.append((label,t-j))
    for name in ('common','shorter','observed_positive','different_stride','absent'):
        z=[l for a,l in labels if a==name]
        if z:return name,None if name=='absent'else min(z)
    return 'boundary',None
def target(y,i):
    # Stop at the first unverified observation; a known positive is absorbing.
    for t in range(i+1,i+10):
        if t>=len(y['world'])or y['world'][t]!=y['world'][i]or y['taken'][t]<y['taken'][t-1]:return -1
        if (y['live'][t]or y['terminal'][t])and y['taken'][t]-y['taken'][i]>.25:return 1
        if not y['live'][t]:return -1
    return 0
def run(d):
    manifest=json.loads((d/'observations.json').read_bytes())
    expected=json.loads((d/'验证事件.json').read_bytes())['validation']
    index={v['case']:v for v in expected};all_counts=Counter();blinded=Counter();rows=0
    for record in manifest['rows']:
        if record['section']!='validation':continue
        p=d/'inputs'/(record['case']+'.npz')
        verify(hashlib.sha256(p.read_bytes()).hexdigest()==record['identity'],'input binding')
        with np.load(p,allow_pickle=False)as data:y={k:data[k].tolist()for k in data.files}
        ref=index[record['case']];ticks={t:i for i,t in enumerate(y['f'])}
        found=[];harm=y['taken']
        for t in range(1,len(harm)):
            if harm[t]-harm[t-1]<=.25:continue
            k,dt=count_event(y,t,ticks);all_counts[k]+=1
            found.append([t,k,dt,harm[t]-harm[t-1],y['terminal'][t]])
            if y['terminal'][t]:blinded[k]+=1
        verify(found==ref['events']['events'],record['case']+' event')
        verify((record['outcome']=='death')==(y['terminal'][-1]and harm[-1]>harm[-2]),'terminal hit')
        values=Counter();valid=0;deltas=[];observed=[]
        for i,t in enumerate(y['f']):
            if not y['eligible'][i]:continue
            label=target(y,t);values[label]+=1
            if label>=0:
                score=y['forecast'][t];deltas.append(-math.log(max(1.e-7,score if label==1 else 1-score)))
            if all(z in ticks and y['world'][z]==y['world'][t]for z in range(t+3,t+22,3)):observed.append(t)
        metrics=ref['course']['dense_sampled']
        verify(values[-1]==metrics['unknown']and values[1]==metrics['positive']and len(deltas)==metrics['n'],'label count')
        verify(math.isclose(math.fsum(deltas)/len(deltas),metrics['nll'],abs_tol=1e-10),'nll confirmation')
        verify(observed==y['kept_origin'],'prior indices')
        rows+=len(deltas)
    verify(len(index)==24,'observations')
    print('PASS independent reverse event check',dict(all_counts),dict(blinded),rows,'verified 9-tick outcomes')
if __name__=='__main__':run(Path(__file__).resolve().parent)
