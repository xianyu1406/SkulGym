"""Read engine times as doubles around changes in the physics interval."""
from build_geometry import *
from same_input_panel import population
from engine_bench import knobs,inspect_one,Trace
from itertools import combinations
import numpy as np
import variable_clock

def delta(folder):
    inject_geometry(folder)
    def patch(s):
        s=replace(s,'equippedCount skullKey secondKey";','equippedCount skullKey secondKey time64 fixed64 unscaled64 capture32";')
        return after(s,'row[74]=Time.fixedTime;','''
            row[row.Length-4]=Time.timeAsDouble;
            row[row.Length-3]=Time.fixedTimeAsDouble;
            row[row.Length-2]=Time.unscaledTimeAsDouble;
            row[row.Length-1]=Time.captureDeltaTime;''')
    rewrite(folder/'src/BenchCore.cs',patch)
def produce(tag):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    v=read(e/'核验/rng_edges26_review.json')
    must(v['all_checked']and any(k['why']=='physics'for k in v['comparison']),'physics disagreement needed')
    folder=build(tag,delta,('ClockEpoch.cs','AgentLink.cs','BenchCore.cs','GeometryTrial.cs'),
       dict(code=sha(Path(__file__)),earlier=sha(e/'核验/rng_edges26_review.json')))
    prior=read(d/'builds/drawless26/manifest.json')['sources'];current=read(folder/'manifest.json')['sources']
    must(set(prior)==set(current)and [k for k in current if current[k]!=prior[k]]==['BenchCore.cs'],'passive changes')
def plan(key,until,indices=(20,),previous=None):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    panel,parent,cases=population(e);meta=d/'builds/residual26/engine-only.json';r=read(meta)
    must(sha(Path(__file__))==r['extension']['code']and r['program']==sha(meta.parent/'bin/SkulGym.dll')and
         time.time()<until<=time.time()+86400,'build')
    if previous:
        p=e/'核验'/(slug(previous)+'.json');q=read(p)
        must(q['cases']==[20]and q['complete_receipts']and 20 not in indices,'further cases')
    else:must(list(indices)==[20],'diagnostic first')
    jobs=[];roles={};blocks=[]
    for j in indices:
        c=cases[j];blocks.append(c)
        cells=['original','geometry']
        if c['assignment']:cells.reverse()
        for order,kind in enumerate(cells+cells[::-1]):
            name=slug('%s_%02d_%d'%(key,j,order));roles[name]=kind
            env=knobs('residual26',dict(LAB_LOOP='1',LAB_PRESENT_PATH=kind))
            jobs.append([name,'--case',c['case'],'--mode','engine','--build','residual26','--frames',str(c['frames']),
               '--batch','960','--threads','1','--extra',json.dumps(env,separators=(',',':')),'--panel','heldperf',
               '--tape','@runs/'+c['reference']+'/slot01/actions.bin'])
    save(e/'work'/(slug(key)+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
             capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),versions={'residual26':r['program']},
             panel='heldperf',extra_design=sha(panel),roles=roles,jobs=jobs,blocks=blocks,code=sha(Path(__file__)),
             model=sha(here/'variable_clock.py'),prior=sha(p)if previous else None,
             question='Does the starting engine/physics clock residual plus measured times and changing step sizes predict the realized fixed callbacks? No time adjustment, label edits, condition selection or input policy.'))
    print('REGISTERED',len(jobs),indices)
def temporal(t):
    times=t('time64');physics=t('fixed64');dt=t('fixedDt')
    residual=times-physics
    h=float(dt[0]);start=float(residual[0])
    observed=[int(k)for k in (t('fixedNext')-t('fixed'))[:-1]]
    cross=np.flatnonzero(dt[1:]!=dt[:-1])
    result0=dict(frames=t.num,initial=start,initial_step=h,phase=start/h if h else None,
            changes=cross.tolist(),live_residual=[float(residual.min()),float(residual.max())],final_unbracketed=1,
            actual_multiple=[(i,v)for i,v in enumerate(observed)if v!=1][:24],
            frame_count=len(observed),evidence=sha(t.slot/'meter-000.f64'))
    if not(0<=start<h and np.all(dt>0)and np.all(np.diff(times)>=0)):
        result0['excluded']='clock scope'
        return result0
    for name,delta0 in [('native64',np.diff(times)),('scaled32',t('delta')[1:])]:
        exposure=list(zip(delta0.tolist(),dt[1:].tolist()))
        compare=variable_clock.inspect(start,h,exposure,observed)
        proposal=variable_clock.predict(start,h,exposure)
        compare['at_switches']=[dict(at=int(i),dt=float(delta0[i]),before=float(dt[i]),after=float(dt[i+1]),
             predicted=proposal[i],observed=observed[i],phase_before=float(residual[i]))for i in cross[:24]]
        result0[name]=compare
    return result0
def evaluate(key,dest):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');s=read(p)
    must(s['model']==sha(here/'variable_clock.py')and s['code']==sha(Path(__file__)),'model binding')
    data=[];sets=[];counts=Counter()
    for i,block in enumerate(s['blocks']):
        traces=[];summaries=[]
        for job in s['jobs'][4*i:4*i+4]:
            name=job[0];h=e/'实验'/name;b=p.parent/(key+'-receipts')/(name+'.json');receipt=read(b)
            must(not receipt['exit']and len(receipt['hashes'])==4 and all(sha(h/k)==v for k,v in receipt['hashes'].items()),'closed')
            original=e/'实验'/block['reference']/'slot01/actions.bin'
            must(sha(original)==block['sha']and read(h/'manifest.json')['options']['extra']==json.loads(job[job.index('--extra')+1]),'assignment')
            z,raw=inspect_one(h,original,s['versions']['residual26'],1,block['frames']);t=raw[0]
            must(not z['alarms']and not z['page_growth']and t.num>2,'monitor')
            q=temporal(t);q.update(label=name,arm=s['roles'][name],case=block['index'],receipt=sha(b))
            data.append(q);traces.append(t);summaries.append(q)
            counts['trajectories']+=1;counts['covered']+=q['frame_count']
            if 'excluded'in q:counts['ineligible']+=1
            else:
                for k in ('native64','scaled32'):
                    counts[k+'_mismatches']+=q[k]['mismatch']
                    counts[k+'_exact']+=q[k]['mismatch']==0
                counts['switches']+=len(q['changes'])
            print(name,round(q['phase'],6)if q['phase']is not None else None,q['changes'][:5],
                  q.get('native64',{}).get('mismatch'),q.get('scaled32',{}).get('mismatch'),q['actual_multiple'][:4])
        for j,k in combinations(range(4),2):
            a,b=traces[j],traces[k];n=min(a.num,b.num)-1
            identical=bool(np.array_equal(a('delta')[:n+1],b('delta')[:n+1])and np.array_equal(a('fixedDt')[:n+1],b('fixedDt')[:n+1]))
            diff=np.flatnonzero((a('fixedNext')-a('fixed'))[:n]!=(b('fixedNext')-b('fixed'))[:n])
            sets.append(dict(case=block['index'],pair=[j,k],common=n,scaled_schedules_equal=identical,
                  first_different=int(diff[0])if len(diff)else None,disagreements=len(diff)))
    save(e/'核验'/(slug(dest)+'.json'),dict(study=sha(p),code=sha(Path(__file__)),cases=[v['index']for v in s['blocks']],
         summary=counts,rows=data,comparisons=sets,complete_receipts=len(data)==len(s['jobs']),
         scope='First input boundary and subsequent observed durations, no fitting. Final update lacks a subsequent pre-action time sample and is kept outside timing prediction.'))
    print('ACCOUNTED',counts)
if __name__=='__main__':evaluate(*sys.argv[1:3])
