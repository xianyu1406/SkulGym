"""Measure how much of native callback cadence can be accounted for across slow motion.
Treat current and following fixed periods as competing explanations and include
every transition. Never inject these measured endogenous quantities into a game.
"""
from clock_accounting import schedule
from engine_run import *
from time_review import Trace,launch_record,tapetest,table
from contact_review import proof
import numpy as np

def plan(label,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    slug(label);jobs=[]
    for i,(case,mode) in enumerate([('castle','measured'),('mirror','timing'),('castle','timing'),('mirror','measured')]):
        settings=read(here/'research-profile.json')[mode]['settings']
        name=slug(label+'_'+str(i))
        jobs.append([name,'--case',case,'--mode','auto','--frames','48000','--batch','960',
                     '--build','phased01','--threads','1','--extra',json.dumps(settings,separators=(',',':'))])
    must(time.time()<until<=time.time()+86400,'end')
    save(e/'work'/(label+'.json'),dict(issued=stamp(),jobs=jobs,until=until,versions={'phased01':sha(d/'builds/phased01/bin/SkulGym.dll')},
          driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),
          program=sha(Path(__file__)),accounting=sha(here/'clock_accounting.py'),
          purpose='Four new closed-loop workload diagnostics across time-scale and fixed-period changes. Predict from first measured residual and all subsequent time inputs. Compare reported delta, actual clock change, 1:1 proxy, current and next fixed durations. Include changes and frozen ticks. No use in the controller.'))
    print('FROZEN',label,len(jobs))
def summarize(t):
    data=launch_record(t);facts=tapetest(t,t.slot/'actions.bin')
    must(not facts['proposed_diff'] and proof(t.slot)['complete'],'live sampling')
    start=float(t('engineSeconds')[0]-t('physicalSeconds')[0])
    time=t('engineSeconds');physics=t('physicalSeconds');period=t('fixedDt')
    actual=(t('fixedNext')-t('fixed'))[:-1].astype('i8')
    dt=t('delta')[1:];next_h=period[1:];prev_h=period[:-1]
    delta=np.diff(time);paid=np.diff(physics)
    slow=t('speed')[1:]<.99999;paused=t('speed')[1:]==0
    transition=(next_h!=prev_h)
    masks=dict(total=np.ones_like(slow),steady=~(slow|transition),changed=transition,
               stopped=paused,slowed=slow&~paused,irregular=actual!=1)
    result=dict(inputs=t.num,intervals=t.num-1,opening_s=start,periods=np.unique(period).tolist(),scales=np.unique(t('speed')).tolist(),
         coverage={k:int(v.sum())for k,v in masks.items()},fixed_histogram=Counter(int(x)for x in actual),
         largest_step_time_error_s=float(np.max(abs(delta-dt))),models={},terminal=t.end['terminal'],observed=data['endpoint'],
         scope='One-step-ahead closing boundary, last tick not inferred. Diagnostics use exogenous and/or observed timers, not an online forecast.')
    for key,seq,steps in [('reported_next',dt,next_h),('reported_current',dt,prev_h),('observed_next',delta,next_h),('observed_current',delta,prev_h)]:
        if np.any(seq<0)or start<0 or np.any(steps<=0):
            result['models'][key]=dict(unsupported=True);continue
        predicted=np.array([s.callbacks for s in schedule(start,seq,steps)],dtype='i8')
        mismatch=predicted!=actual;index=np.flatnonzero(mismatch)
        result['models'][key]=dict(changed={k:int((mismatch&v).sum())for k,v in masks.items()},
             planned=int(predicted.sum()),measured=int(actual.sum()),earliest=index[:15].tolist(),
             incorrect_period_identity=int(np.count_nonzero(abs(paid-actual*steps)>1e-7)))
    result['unit_rate_assumption_errors']=int((actual!=1).sum())
    return result

def review(label,output):
    e=envroot('SKUL_EVIDENCE');path=e/'work'/(slug(label)+'.json');spec=read(path);items={}
    must(spec['accounting']==sha(here/'clock_accounting.py'),'frozen model')
    for job in spec['jobs']:
        d=e/'实验'/job[0];s=read(d/'safety.json')
        must(not s['faults']and s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged'],'closed')
        t=Trace(d/'slot01');a=summarize(t);items[job[0]]=a
        print(job[0],a['coverage'],{k:z.get('changed',{}).get('total')for k,z in a['models'].items()})
    save(e/'核验'/(slug(output)+'.json'),dict(samples=items,program=sha(Path(__file__)),allocation=sha(path)))
    print('PASS variable fixed-period accounting',len(items))
if __name__=='__main__':review(*sys.argv[1:3])
