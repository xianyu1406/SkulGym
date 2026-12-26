"""Describe the entire observed horizon of a strictly replicated input-only contrast.
Nested horizons from one event are dependent. No scoring or inference beyond observation.
"""
from engine_run import *
from evidence import Trace,readrows
from itertools import islice
import numpy as np

def intervals(values):
    if not values:return []
    rows=[];start=1;last=values[0]
    for t,y in enumerate(values[1:],2):
        if y!=last:rows.append([start,t-1,last]);last=y;start=t
    rows.append([start,len(values),last])
    return rows
def classify(avoided,gross):
    if not avoided and not gross:return 'same'
    if avoided>=0 and gross>=0:return 'keep'
    if avoided<=0 and gross<=0:return 'omit'
    return 'less_harm_less_gross'if avoided>0 else'more_harm_more_gross'
def extract(t,i,n):
    must(t.num>=i+n and i>0,'horizon')
    values={}
    for k in ('taken','hp','damage'):
        values[k]=(t(k)[i:i+n]-t(k)[i-1]).tolist()
    exposure=list(islice(readrows(t.witness),i+1,i+n))
    must(len(exposure)==n-1 and all(q['frame']==i+j+1 for j,q in enumerate(exposure)),'pre-action sequence')
    for k in ('taken','hp','damage'):
        series=np.array([q[k]for q in exposure])
        must(np.allclose(series,t(k)[i:i+n-1],rtol=0.,atol=.001),'post alignment '+k)
    def begin(k):
        return next((n+1 for n,v in enumerate(k)if v),None)
    dash=[q['actionType']=='Dash'for q in exposure]
    evasion=[q['evasion']if q.get('hasEvasion')else None for q in exposure]
    defence=next((m+1 for m,(x,y)in enumerate(zip(dash,evasion,strict=True))if x and y),None)
    return dict(actual_pressed=int(t('pressed')[i]),held=int(t('held')[i]),first_dash=begin(dash),first_dash_evasion=defence,
        first_harm=begin([x>0 for x in values['taken']]),dash=intervals(dash),evasion=intervals(evasion),
        action=intervals([q['actionType']for q in exposure]),series=values)
def panel(keep,omit):
    x=keep['series'];y=omit['series']
    rows=[]
    for i in range(len(x['taken'])):
        saved=y['taken'][i]-x['taken'][i];lost=x['hp'][i]-y['hp'][i];progress=x['damage'][i]-y['damage'][i]
        rows.append(dict(after=i+1,avoided=saved,hp=lost,gross=progress,status=classify(saved,progress)))
    return rows
def review(label,output):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(label)+'.json');a=read(p);q=e/'work/dash_replays25.json'
    plan=read(q);must(sha(q)==a['tape_plan'],'transcript')
    result={}
    for case,m in a['cases'].items():
        if not m.get('windows',{}).get('180',{}).get('accepted'):continue
        f=m['index'];data={}
        for tag in m['context']['runs']:
            t=Trace(e/'实验'/slug(tag)/'slot01')
            must(sha(t.witness)==m['rows'][tag]['source']and sha(t.slot/'meter-000.f64')==m['rows'][tag]['meter'],'readback')
            role=plan['roles'][tag];found=extract(t,f,180)
            if role in data:must(data[role]==found,'not internally equal')
            data[role]=found
        left=data['keep'];right=data['omit'];timeline=panel(left,right)
        must((left['actual_pressed']^right['actual_pressed'])==32 and (left['held']^right['held'])==32,'bit-level actuation')
        for h,w in m['windows'].items():
            must(w['accepted']and all(timeline[int(h)-1][k]==w['results'][k]for k in ('avoided','hp','gross')),'same endpoint')
        bands=intervals([s['status']for s in timeline])
        result[case]=dict(timings=data,curve=timeline,bands=bands)
        print(case,f,left['first_dash'],left['first_dash_evasion'],left['first_harm'],right['first_harm'],bands)
    save(e/'核验'/(slug(output)+'.json'),dict(source=sha(p),reader=sha(Path(__file__)),cases=result,
        scope='Descriptive 1..180 controls after the original issue. States after the final control come from meter channels; action and evasion only cover pre-action rows 1..179. No independence of windows. Damage is gross game progress and is not credited to a specific attacker.'))
if __name__=='__main__':review(*sys.argv[1:3])
