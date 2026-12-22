"""External validation of fixed-step timing prediction on preselected later chapters.

No values are estimated from the outcome. All registered fixtures are reported.
If no fixed-period/one-room tape exists, the diagnostic is not applicable.
"""
from __future__ import annotations
from engine_run import *
from timing_pairs import encode_intervals,prepare
from clock_phase import predict
from time_review import Trace,tapetest
from contact_review import proof
from phase_gate import status,feasible
import numpy as np
from collections import Counter

SOURCES=[('twins','longidx_twins01',0),('chimera','longidx_chimera01',60),
         ('late','longidx_late01',0),('hero','longidx_hero01',60)]
def design(key,build,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');slug(key);slug(build)
    must(time.time()<until<=time.time()+86400,'end date')
    rows=[];conditions={}
    for i,(case,source,pre) in enumerate(SOURCES):
        home=e/'实验'/source
        path=home/'slot01/actions.bin';replay_mask(path,1680)
        safe=read(home/'safety.json')
        must(safe['no_clients']and not safe['faults']and safe['save_unchanged']and safe['original_binaries_unchanged'],'recording')
        tag=slug(key+'_'+case)
        extras=dict(LAB_CLOCK='native',LAB_NO_CAPTURE='1',LAB_PACE='60',LAB_CALLBACKS='1',LAB_RANDOM='1',LAB_SETTLE_AT=str(pre))
        rows.append([tag,'--mode','full','--case',case,'--threads','1','--frames','1680','--batch','420','--build',build,'--tape',
                     '@runs/'+source+'/slot01/actions.bin','--extra',json.dumps(extras,separators=(',',':'))])
        conditions[tag]=dict(source=source,tape=sha(path),common_lead=pre)
    plan=dict(conditions=conditions,jobs=rows,issued=stamp(),until=until,driver=sha(here/'engine_run.py'),
           guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),versions={build:sha(d/'builds'/build/'bin/SkulGym.dll')},
           design=sha(e/'基准/design02.json'),protocol=sha(Path(__file__)),forecaster=sha(here/'clock_phase.py'),
           window=sha(here/'phase_gate.py'),method=sha(here/'timing_pairs.py'),
           purpose='Four previously unused time traces. Evaluate per-step counts from initial residual and next timing intervals. Two paced and two free launches per eligible replay, all before/after control checks. Distinguish raw non-capture handoff from playback. No claims for timeScale changes, extra loads, zero or long intervals.')
    save(e/'work'/(key+'.json'),plan)
    print('FROZEN four new timing traces',key)
def follow(key,panel,build,until):
    e=envroot('SKUL_EVIDENCE');q=read(e/'work'/(slug(key)+'.json'))
    must(q['forecaster']==sha(here/'clock_phase.py')and q['window']==sha(here/'phase_gate.py')and q['method']==sha(here/'timing_pairs.py'),'frozen predictor')
    results=[];retained=[]
    for job in q['jobs']:
        name=job[0];p=e/'实验'/name;t=Trace(p/'slot01')
        spec=q['conditions'][name]
        src=e/'实验'/spec['source']/'slot01/actions.bin'
        must(spec['tape']==sha(src),'source')
        controls=tapetest(t,src)
        must(proof(t.slot)['complete']and not any(controls[k]for k in ('held_errors','unread','bind_errors','gaps','sensor_errors')),'engine stream')
        v=dict(label=name,case=t.end['case'],frames=t.num,closed=t.end['terminal'],actual_fixed=controls['fixed_steps'],eligible=False)
        reasons=[]
        if t.num!=1680:reasons.append('incomplete')
        if not np.all(t('speed')==1)or np.ptp(t('fixedDt')):reasons.append('speed/period change')
        if len(set(t('room')))>1:reasons.append('room transition')
        raw=np.diff(t('rawClock'))
        if not all(np.all((vec>0.)&(vec<.25))for vec in [t('delta'),t('unscaled'),raw]):reasons.append('outside clock format')
        if not reasons:
            encode_intervals(t)
            h=float(t('fixedDt')[0]);r=float(t('engineSeconds')[0]-t('physicalSeconds')[0])
            y=(t('fixedNext')-t('fixed'))[:-1]
            guessed=predict(r%h,h,t('delta')[1:])
            directly_measured=predict(r%h,h,np.diff(t('engineSeconds')))
            v.update(eligible=True,raw_source_intervals=len(y),reported_step_errors=int(np.sum(guessed!=y)),
               time_counter_errors=int(np.sum(directly_measured!=y)),first_errors=np.flatnonzero(guessed!=y)[:12].tolist())
            retained.append(name)
        v['outside']=reasons;results.append(v)
        print(name,t.num,reasons,'reported step errors on no-capture source',v.get('reported_step_errors'))
    save(e/'核验'/(slug(panel)+'-eligibility.json'),dict(original=sha(e/'work'/(key+'.json')),records=results))
    must(retained,'no compatible clocks')
    prepare(panel,build,retained,until)
def verify(key,panel,tag):
    e=envroot('SKUL_EVIDENCE');q=read(e/'work'/(slug(key)+'.json'))
    f=read(e/'核验'/(slug(panel)+'-eligibility.json'))
    trial=read(e/'work'/(panel+'.json'))
    must([r['label']for r in f['records']if r['eligible']]==trial['order'],'eligibility')
    must(q['forecaster']==sha(here/'clock_phase.py')and q['window']==sha(here/'phase_gate.py'),'version')
    from phase_validation import validate
    validate(panel,tag)
