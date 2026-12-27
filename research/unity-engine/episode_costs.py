"""Account for wall intervals of complete interactive episodes and process peak increments.

Only the reader is game-specific. Profile arrays may come from an independent
adapter with the same timing endpoints and units.
"""
import sys
from pathlib import Path

import numpy as np
from actor_review import load_actor
from engine_run import envroot,must,read,save,sha,slug

SLICES=('reading','planning','journal','unassigned','gap')
def vicinity(anchors,radius):
    n=len(anchors)
    indices=np.flatnonzero(anchors)
    marks=np.zeros(n+1,dtype=np.int64)
    np.add.at(marks,np.maximum(indices-radius,0),1)
    np.add.at(marks,np.minimum(indices+radius+1,n),-1)
    return np.cumsum(marks[:-1])>0
def interval_audit(m,hz):
    n=len(m['before'])
    must(n>1 and m['before'][0]==0 and hz>0,'time stream')
    gap=m['before']-np.r_[0,m['end'][:-1]]
    duration=m['end']-m['before']
    other=duration-m['reading']-m['planning']-m['journal']
    segments={k:m[k] for k in SLICES[:3]};segments.update(unassigned=other,gap=gap)
    must(all(v.shape==(n,) and np.isfinite(v).all()and np.min(v)>=0 for v in segments.values()),'segment')
    total=sum(segments.values());wall=m['end'][-1]
    must(np.all(total==np.diff(np.r_[0,m['end']])) and np.all(total>0) and total.sum()==wall,'closed')
    def partition(mask):
        count=int(np.count_nonzero(mask))
        return dict(n=count,time=float(total[mask].sum()/hz),seconds={k:float(v[mask].sum()/hz)for k,v in segments.items()})
    ui=(m['blocked']!=0)|(m['dialogue']!=0)|(m['interacting']!=0)
    static=~ui&(m['scale']<=0)
    live=~(ui|static);fight=m['enemyCount']>0
    groups=dict(interface=ui,paused=static,combat=live&fight,clear=live&~fight)
    must(np.all(sum(mask.astype('i4')for mask in groups.values())==1),'exclusive')
    entered=(m['roomAfter']!=m['room'])|np.r_[False,m['roomAfter'][:-1]!=m['room'][1:]]
    windows={'room_'+str(d):vicinity(entered,d)for d in (0,30,120)}
    # Exactly ceil(1%) with stable ordering for tied intervals.
    slow=np.zeros(n,dtype=bool);slow[np.argsort(-total,kind='stable')[:(n+99)//100]]=True
    windows.update(slow=slow,slow_near=slow&windows['room_120'],slow_ui=slow&ui,
                   ui_away=ui&~windows['room_120'],combat_away=groups['combat']&~windows['room_120'])
    return dict(overall=partition(np.ones(n,dtype=bool)),activity={k:partition(v)for k,v in groups.items()},
        overlap={k:partition(v)for k,v in windows.items()},
        longest=dict(tick=int(total.argmax()),seconds=float(total.max()/hz)),
        observed_room_changes=int(entered.sum()))

def watermarks(phases):
    prior=0.;stages={};records=[]
    for r in phases:
        label=r['phase'];p=float(r['peak'])
        must(p>=0 and np.isfinite(p) and r['n']>0,'sample')
        key='startup' if label=='boot' else 'initial' if label.startswith('reset')or label=='active' else (
            'finish' if label=='after_last_ack' else 'world' if r['room']>=0 else 'unknown')
        detail=stages.setdefault(key,dict(increment=0.,last=0.,samples=0))
        if p>prior:
            records.append(dict(phase=label,group=key,room=r['room'],delta=round(p-prior,4),high=p))
            detail['increment']+=p-prior;prior=p
        detail['last']=prior;detail['samples']+=r['n']
    must(abs(sum(s['increment']for s in stages.values())-prior)<1e-4 and prior>0,'coverage')
    return dict(highest=prior,stages=stages,changes=records)
def total(rows):
    def combine(pieces):
        n=sum(t['n']for t in pieces);duration=sum(t['time']for t in pieces)
        seconds={k:sum(t['seconds'][k]for t in pieces)for k in SLICES}
        must(abs(sum(seconds.values())-duration)<1.e-6,'closed totals')
        return dict(n=n,time=duration,seconds=seconds,share={k:v/duration if duration else None for k,v in seconds.items()})
    result=dict(overall=combine([r['overall'] for r in rows]))
    for k in ('activity','overlap'):
        result[k]={key:combine([r[k][key]for r in rows])for key in rows[0][k]}
    full=result['overall']['time']
    must(abs(sum(r['time']for r in result['activity'].values())-full)<1.e-6,'exclusive total')
    return result
def audit(name,labels):
    e=envroot('SKUL_EVIDENCE');out=e/'核验'/(slug(name)+'_costs.json')
    must(labels and len(set(labels))==len(labels),'batches')
    data=[];refs={};cases={}
    for label in labels:
        src=e/'核验'/(slug(label)+'_rooms.json');q=read(src);refs[label]=sha(src)
        must(q['qualified'] and q['summary']['all_confirmed'] and not q['summary']['pressure'],'engineering screen')
        folder=e/'实验'/(label+'_clients')
        for lane,record in zip(q['lanes'],q['sample']['lanes'],strict=True):
            i=lane['slot'];p=folder/('slot%02d'%i)
            must(i==record['slot'] and lane['meter']==sha(p/'actor.f64')and lane['n']==record['frames'],'meter')
            m,hz,_,_=load_actor(p)
            costs=interval_audit(m,hz)
            must(costs['overall']['n']==lane['n'],'control count')
            data.append(dict(label=label,slot=i,case=q['case'],terminal=lane['cause'],intervals=costs,
                wall=lane['elapsed'],unscoped=lane['elapsed']-costs['overall']['time'],memory=watermarks(record['phases'])))
        must(abs(max(x['memory']['highest']for x in data if x['label']==label)-q['summary']['peak'])<.02,'lifetime peak')
    for case in sorted(set(v['case']for v in data)):
        rows=[r for r in data if r['case']==case];s=total([v['intervals']for v in rows])
        cases[case]=s
        print(case,len(rows),s['overall']['n'],round(s['overall']['time'],2),[round(v*100,2)for v in s['overall']['share'].values()],
              [round(v['time']*100/s['overall']['time'],2)for v in s['activity'].values()])
    obj=dict(program=sha(Path(__file__)),inputs=refs,episodes=data,summary=cases,
      scope='Client-seconds, not concurrent throughput. Unassigned time includes the engine and everything not timed separately. Resource phases may lag. Overlapping windows cannot be added.')
    if out.exists():must(obj==read(out),'repeat')
    else:save(out,obj)
if __name__=='__main__':audit(sys.argv[1],sys.argv[2:])
