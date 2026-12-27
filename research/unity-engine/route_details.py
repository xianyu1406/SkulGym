"""Reconstruct observed progress-clock ratios and available exposure for approved long actor studies."""
from engine_run import *
from actor_review import load_actor
from actor_pairs import compare
from route_scales import summary,contrast,verify_report
import numpy as np

def lane(slot,n,case,mode,index,width,wall,start,end,cpu,check):
    game=slot/'e000';record=read(game/'result.json')
    a=read(game/'entry.json');b=read(game/'latest.json')
    must(record['frames']==n==b['frame']and a['frame']==0 and 0<=a['playSeconds']and 0<=b['playSeconds']and
        a['difficulty']==b['difficulty']==(-1 if case=='castle'else 10)and
        math.isclose(record['monotone_end']-record['monotone_begin'],end-start,abs_tol=.00001),'game')
    for k in ('room','hp','bossKills','damage','taken','playSeconds','chapter'):
        if k in record['endpoint']:must(record['endpoint'][k]==b[k],k)
    m,hz,workers,_=load_actor(slot)
    keys=np.fromfile(slot/'actions.bin',dtype='<i4')
    valid=(m['held']==keys)&(m['sampled']==262143)&(m['bind']==m['unity'])
    burst=valid&(m['scale']>0)&(m['blocked']==0)&(m['dialogue']==0)&(m['interacting']==0)&(m['enemyCount']>0)
    fixed=int(np.sum(m['fixedAfter']-m['fixed']))
    must(len(keys)==n and workers==1 and int(valid.sum())==n and b['room']==check['room'] and
         fixed==check['fixed']and record['terminal']==check['cause']and
         ('combat'not in check or int(burst.sum())==check['combat']),'exposures')
    timing={k:float(np.mean(m[k])*1e6/hz)for k in ('reading','planning','journal','work')}
    return dict(case=case,mode=mode,slot=index,width=width,inclusive=wall,controls=n,combat=int(burst.sum()),fixed=fixed,
       cpu=cpu,start=start,end=end,room=b['room'],bosses=b['bossKills'],chapter=b['chapter'],terminal=record['terminal'],
       timer_in=a['playSeconds'],timer_out=b['playSeconds'],entry=sha(game/'entry.json'),exit=sha(game/'latest.json'),
       metadata=sha(game/'result.json'),meter=sha(slot/'actor.f64'),timing_us=timing,commands=sha(slot/'actions.bin'))
def earlier(e,i):
    evidence=e/'核验/actor_route26b_result.json';ref=read(evidence)
    row=ref['rows'][i];sem=row['case']
    base=e/'work/actor_route26b.json';record=read(base)['allocation'][i];tag=record['label'];p=e/'实验'/tag/'slot01'
    must(ref['accepted']and ref['study']==sha(base)and all(sha(p/k)==v for k,v in row['measurement'].items())
            and record['case']==sem,'earlier')
    file=e/'work/actor_route26b-receipts'/(tag+'.verified.json')
    must(read(file)==row,'same recorded run')
    r=lane(p,row['actual'],sem,'original',1,1,row['inclusive'],0,row['active_s'],row['cpu_s'],
        dict(room=row['progress']['room'],fixed=row['controls']['fixed_steps'],cause=row['terminal']))
    return dict(source=sha(file),label=tag,aggregate=sha(evidence),lanes=[r],totals=summary([r])),p
def current(e,tag):
    f=e/'核验'/(slug(tag)+'_rooms.json');v=read(f);spec=e/'work'/(tag+'.json');s=read(spec)
    p=e/'实验'/s['unit']['label'];n=s['width'];a=v['summary']
    must(v['qualified']and v['queries']and v['enrollment']==sha(spec)and v['width']==len(v['lanes'])==n and
        v['summary']['all_confirmed']and not a['pressure']and read(p/'safety.json')['no_clients'],'confirmed')
    lanes=[]
    for q in v['lanes']:
        i=q['slot'];slot=p/('slot%02d'%i)
        row=lane(slot,q['n'],v['case'],'guarded',i,n,v['wall'],q['start'],q['end'],q['cpu'],
             dict(room=q['room'],fixed=q['steps'],cause=q['cause'],combat=q['controls_in_combat']))
        must(row['meter']==q['meter']and row['commands']==q['actions'],'measurement')
        lanes.append(row)
    z=summary(lanes)
    for x,y in [('active_hz','controls_hz'),('inclusive_hz','cold'),('unblocked_combat_hz','exposed'),('cpu_per10k','cpu10k')]:
        must(math.isclose(z[x],a[y],rel_tol=1.e-8),'resource rate')
    return dict(source=sha(f),label=tag,lanes=lanes,totals=z),p/'slot01'
def make(tags):
    e=envroot('SKUL_EVIDENCE');runs=[];previous={};roots={}
    for i in (0,1):
        v,p=earlier(e,i);runs.append(v)
        roots[v['lanes'][0]['case']]=(v,p)
    for tag in tags:
        v,path=current(e,tag);first=v['lanes'][0];c=first['case'];n=v['totals']['width']
        if n==1:
            ref,source=roots[c];left,right=load_actor(source),load_actor(path)
            comp=compare(left,right);v['observed_prefix']=comp
            length=comp['common_prefix'];v['prefix_timing']=[]
            if length:
                for arr,hz,_,_ in (left,right):
                    v['prefix_timing'].append({k:float(arr[k][:length].sum()/hz)for k in ('reading','planning','journal','work')})
            del left,right
            previous[c]=v
        else:ref=previous[c]
        v['comparison']=dict(source=ref['source'],ratios=contrast(ref['lanes'],v['lanes']))
        runs.append(v)
    data=dict(schema='observed-session-scales/v1',runs=runs,method=sha(Path(__file__)),math=sha(here/'route_scales.py'),
       scope='Finite autonomous profiles. Independent actions and histories. Endpoint timer increments are not checked for intermittent resets. No causal speed or win-rate estimate.')
    verify_report(data);return data
if __name__=='__main__':
    out=envroot('SKUL_EVIDENCE')/'核验'/(slug(sys.argv[1])+'.json')
    d=make(sys.argv[2:]);save(out,d)
    for r in d['runs']:
        z=r['totals']
        print(r['label'],round(z['active_hz'],1),z['observed_s'],round(z['net_timer_hz'],2)if z['net_timer_hz']else None,r.get('observed_prefix',{}).get('common_prefix'))
