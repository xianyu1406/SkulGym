"""Two-factor timing experiment. The only external channels are original
controls, recorded time values, and a single normalized clock remainder.
Never pass future in-game outcomes or target physical step counts to Unity.
"""
from __future__ import annotations
from engine_run import *
from time_review import Trace,intrinsic,tapetest,table
from timing_pairs import encode_intervals
from contact_review import proof
import numpy as np

VARIANTS=('plain','offset','release','both')
def phase(t):
    h=float(t('fixedDt')[0])
    return float((t('engineSeconds')[0]-t('physicalSeconds')[0])%h/h)
def record(key,build,names,until,repeat=2):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    dest=e/'核验'/slug(key);dest.mkdir()
    slug(build);jobs=[];inputs={};order={}
    must(time.time()<until<=time.time()+86400 and 0<len(names)<=8 and repeat in (1,2),'finite protocol')
    for i,ref in enumerate(names):
        origin=e/'实验'/slug(ref);source=origin/'slot01'
        t=Trace(source)
        s=read(origin/'safety.json')
        must(s['no_clients']and not s['faults']and s['original_binaries_unchanged'] and s['save_unchanged'],'clock trace')
        hold=int(t.spec['options']['extra'].get('LAB_SETTLE_AT',0))
        must(t.num>hold+1 and t('engineSeconds')[hold]==t('engineSeconds')[hold+1],'unexpected handoff')
        folder=dest/ref;folder.mkdir()
        tape=folder/'input.bin';clock=folder/'input.times';initial=folder/'input.phase'
        shutil.copyfile(source/'actions.bin',tape);tapetest(t,tape)
        with clock.open('xb')as f:f.write(encode_intervals(t))
        with initial.open('xb')as f:f.write(struct.pack('<d',phase(t)))
        inputs[ref]=dict(tape=sha(tape),clock=sha(clock),initial=sha(initial),source=sha(source/'meter-000.f64'),world=t.end['case'],n=t.num,at=hold)
        pattern=list(VARIANTS[i%4:]+VARIANTS[:i%4])
        for j,mode in enumerate(pattern if repeat==1 else pattern+list(reversed(pattern))):
            offset=mode in ('offset','both');release=mode in ('release','both')
            tag=slug(f'{key}_{i:02d}_{j}')
            order[tag]=dict(source=ref,mode=mode,repeat=j//4)
            v=dict(LAB_CLOCK='simulation',LAB_CALLBACKS='1',LAB_RANDOM='1',LAB_TRACE_RATE='free',LAB_REPLAY_DELAY='1',
                   LAB_TITLE_PHASE='center'if offset else 'observe',LAB_RECORD_BOUNDARY='1'if release else '0')
            if offset:v['LAB_TRANSFER_RESIDUAL']='1'
            jobs.append([tag,'--mode','full','--build',build,'--case',t.end['case'],'--frames',str(t.num),'--tape',str(tape),
                '--batch','420','--threads','1','--extra',json.dumps(v,separators=(',',':'))])
    save(e/'work'/(key+'.json'),dict(jobs=jobs,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),
       guard=sha(here/'resources.py'),versions={build:sha(d/'builds'/build/'bin/SkulGym.dll')},design=sha(e/'基准/design02.json'),
       issued=stamp(),until=until,labels=order,inputs=inputs,code=sha(Path(__file__)),
       purpose='Mechanism study after observing handoff stalls. Cross initial clock remainder and original clock-mode release. Count every native update. First n-1 intervals have a following observation in source, report final interval and complete outcome separately.'))
    print('FROZEN clock-factor series',key,len(jobs),len(inputs))
def evaluate(e,d,metadata,info):
    source=metadata['source'];role=metadata['mode']
    p=d/'slot01';t=Trace(p)
    state=read(d/'safety.json');must(all(state[k]for k in ('no_clients','save_unchanged','original_binaries_unchanged'))and not state['faults'],'shutdown')
    origin=e/'实验'/source/'slot01';ref=Trace(origin)
    must(sha(origin/'meter-000.f64')==info['source']and t.num==ref.num==info['n'],'transition coverage')
    signal=table(p/'replay-clock.tsv')
    must(signal['samples']==signal['applied']==t.num and signal['restoredHz']==60 and signal['switches']==int(role in ('release','both'))and signal['at']==info['at'],'API calls')
    q=tapetest(t,origin/'actions.bin')
    must(not any(q[k]for k in ('held_errors','unread','gaps','bind_errors','sensor_errors'))and proof(p)['complete'],'delivery')
    m=intrinsic(ref,t)
    clock=(t('fixedNext')-t('fixed')).astype('i8')
    original=(ref('fixedNext')-ref('fixed')).astype('i8')
    measured=np.diff(t('engineSeconds'))
    actual=np.diff(ref('engineSeconds'))
    zeros=np.flatnonzero(measured==0).tolist()
    differing=(clock!=original)
    delta=abs(phase(t)-phase(ref))
    precise=min(delta,1.-delta)*1e6*float(ref('fixedDt')[0])
    return dict(tag=d.name,case=t.end['case'],ref=source,condition=role,marker=signal['at'],api_release=signal['switches'],inputs=t.num,
        residual_source=phase(ref),residual_current=phase(t),distance_us=precise,zero_intervals=zeros,
        changed_steps=int(np.sum(differing[:-1])),last_mismatch=bool(differing[-1]),all_steps=int(np.sum(differing)),
        at_transition=int(clock[info['at']]),reference_at_transition=int(original[info['at']]),first_steps=np.flatnonzero(differing).tolist()[:12],
        maximum_clock_error_us=float(np.max(np.abs(measured-actual))*1e6),
        same_scaled=int(np.sum(t('delta')==ref('delta'))),same_managed=int(np.sum(t('globalDt')==ref('globalDt'))),
        first_core=m['first'],end_diff=[k for k,v in m['end'].items()if not v],fidelity=m,elapsed=t.end['wall'],
        rate=t.end['rate'],meter=sha(p/'meter-000.f64'))
def review(key,label):
    e=envroot('SKUL_EVIDENCE');q=read(e/'work'/(slug(key)+'.json'));rows=[]
    for job in q['jobs']:
        tag=job[0];meta=q['labels'][tag];signal=q['inputs'][meta['source']]
        t=Path(job[job.index('--tape')+1])
        must(sha(t)==signal['tape']and sha(t.with_suffix('.times'))==signal['clock']and sha(t.with_suffix('.phase'))==signal['initial'],'clock hashes')
        rows.append(evaluate(e,e/'实验'/tag,meta,signal))
    series={}
    for role in VARIANTS:
        group=[r for r in rows if r['condition']==role]
        series[role]=dict(n=len(group),known_intervals=sum(r['inputs']-1 for r in group),
              different=sum(r['changed_steps']for r in group),last_errors=sum(r['last_mismatch']for r in group),
              exact_steps=sum(r['all_steps']==0 for r in group),exact_core=sum(r['first_core']is None for r in group),
              exact_end=sum(not r['end_diff']for r in group),max_residual_distance_us=max(r['distance_us']for r in group),
              median_rate=statistics.median(r['rate']for r in group),same_observed_clock=sum(r['maximum_clock_error_us']<1 for r in group))
        print(role,series[role])
    save(e/'核验'/(slug(label)+'.json'),dict(arms=series,rows=rows,version=sha(Path(__file__)),source=sha(e/'work'/(key+'.json'))))
if __name__=='__main__':review(*sys.argv[1:3])
