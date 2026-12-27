"""Compare all exposures to a pre-selected room up to the shortest observed exit."""
from collections import Counter
from pathlib import Path
import sys
import numpy as np

from actor_review import load_actor
from engine_run import envroot,must,read,save,sha,slug

def context(t,m,labels):
    return dict(tick=t,why=labels[int(m['why'][t])],head=labels[int(m['skull'][t])],**{k:float(m[k][t])for k in
         ('hp','shield','dashCd','risk9','expectedStrike','requested','footX','footY','enemyCount')})
def summarize(m,labels,i,j,after):
    n=len(m['tick']);must(0<=i<j<=n,'interval')
    def curve(key):
        lo=m[key][i:j];last=m[key][j]if j<n else after[key]
        return np.diff(np.r_[lo,last])
    delta=curve('taken');attacks=curve('damage')
    must(np.min(delta)>=0 and np.min(attacks)>=0,'monotone')
    keys=m['pressed'][i:j].astype('i4')
    groups=Counter(labels[int(x)].partition(' ')[0]for x in m['why'][i:j])
    hits=[dict(context(i+int(k),m,labels),offset=int(k),amount=float(delta[k]))for k in np.flatnonzero(delta>0)]
    return dict(begin=i,end=j,n=j-i,loss=float(delta.sum()),output=float(attacks.sum()),hits=hits,labels=dict(groups),
        attack=int(np.sum((keys&(64|128|256))>0)),dash=int(np.sum((keys&32)>0)),swap=int(np.sum((keys&512)>0)))
def report(name,source,number):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(name)+'_onset.json')
    file=e/'核验'/(slug(source)+'_room_pressure.json');data=read(file)
    rows=[];missing=[];obs=[]
    for v in data['processes']:
        slot=v['slot'];k=v['label'];a=next((s for s in v['rooms']if s['room']==number),None)
        if a is None or a['first'] is None:
            missing.append([k,slot]);continue
        obs.append((v,a))
    limit=min(a['stop']-a['first']['frame']for _,a in obs)
    for v,a in obs:
        slot=v['slot'];k=v['label']
        f=e/'实验'/(k+'_clients')/('slot%02d'%slot)
        reference=e/'核验'/(k+'_rooms.json')
        must(data['refs'][k]==sha(reference) and sha(f/'actor.f64')==
          read(reference)['lanes'][slot-1]['meter']and sha(f/'actor.labels')==v['labels'],'source')
        m,_,_,labels=load_actor(f)
        first=a['first']['frame'];z=a['measures']['no_output'];end=a['stop']
        def window(i,j):return summarize(m,labels,i,j,a['after'])
        gap=window(z['start'],z['start']+z['n'])if z['n']else None
        result=dict(label=k,slot=slot,initial=a['first'],status=v['stop'] if a['terminal']else 'left',
            opening=window(first,first+limit),whole=window(a['begin'],end),gap=gap)
        must(result['whole']['loss']==a['measures']['incoming']and
             result['whole']['output']==a['measures']['outgoing']and(not gap or gap['output']==0),'accounting')
        rows.append(result)
        print(k,slot,result['status'],result['opening']['loss'],result['opening']['output'],(gap['n'],gap['loss'])if gap else '-')
    record=dict(source=sha(file),code=sha(Path(__file__)),room=number,limit=limit,skipped=missing,rows=rows,
         scope='Post hoc condition, from first live control through the shortest availability interval. Outputs and harm are independent game counters, not assigned to a source.')
    if p.exists():must(read(p)==record,'repeat')
    else:save(p,record)
if __name__=='__main__':report(sys.argv[1],sys.argv[2],int(sys.argv[3]))
