"""Does a different held-out process's unscaled cadence explain arrival without copying the target clock?
This is a non-deployable diagnostic with fixed, pre-recorded actions only.
"""
from engine_run import *
from delta_contrast import pick,materialize,criteria,validate_interval_log,Trace,describe,service,arm,tapetest,table
from itertools import permutations
from collections import defaultdict
import statistics,numpy as np

def uniform_order(j):
    orders=list(permutations(['fixed','normal','mirror']))
    # Two sources per starting condition in sorted order, with opposite order on the second.
    a=orders[(j//2)%len(orders)]
    return a if j%2==0 else a[::-1]

def register(key,build,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    must(time.time()<until<=time.time()+86400 and not(e/'work'/(slug(key)+'.json')).exists(),'finite new study')
    folder=e/'核验'/(key+'_tracks');folder.mkdir()
    house=e/'基准/cadencepool.panel.json';window=read(house)
    program=d/'builds'/slug(build);m=read(program/'manifest.json')
    must(m['dll']==sha(program/'bin/SkulGym.dll')and 'DeltaObservation.cs'in m['sources'],'diagnostic')
    donors={'normal':'capture_cadencepool_5','mirror':'domain_live01_mirror0'}
    timings={};origins={};seeds=set()
    for role,name in donors.items():
        h=e/'实验'/name/'slot01';t=Trace(h)
        must(t.spec['options']['extra']['LAB_CLOCK']=='wall'and t.spec['options']['extra']['LAB_PACE']=='60','reference')
        must(not any(json.loads(r)['pressure']for r in(h.parent/'resources.jsonl').open('rb')),'donor pressure')
        timings[role]=t('unscaled').astype('<f4')
        must(np.isfinite(timings[role]).all()and np.all((timings[role]>0)&(timings[role]<1)),'measured cadence')
        origins[role]=dict(observed=name,source=sha(h/'meter-000.f64'),n=t.num)
        seeds.add(t.spec['case']['request']['seed'])
    jobs=[];tokens={};choices={}
    for j,(name,case,checksum,flag) in enumerate(pick(e)):
        t=Trace(e/'实验'/name/'slot01')
        must(t.spec['case']==window['cases'][case]and t.spec['case']['request']['seed']not in seeds and
                sha(t.slot/'meter-000.f64')==checksum,'non-overlapping target and donor')
        original=t.recording/'actions.bin';tapetest(t,original)
        for i,mode in enumerate(uniform_order(j)):
            src=folder/f'input_{j}_{i}.bin'
            data=timings['normal'if mode=='fixed'else mode][:t.num]
            must(len(data)==t.num,'no padding')
            materialize(src,original.read_bytes());materialize(src.with_suffix('.delta'),data.tobytes())
            name0=slug(f'{key}_{j}_{i}')
            cfg=dict(arm('required'),LAB_DELTA_TEST='fixed'if mode=='fixed'else'recorded')
            jobs.append([name0,'--case',case,'--panel','cadencepool','--mode','full','--build',build,'--frames',str(t.num),
                         '--threads','1','--batch','960','--extra',json.dumps(cfg,separators=(',',':')),'--tape',str(src)])
            tokens[name0]=sha(src)
            choices[name0]=dict(source=name,case=case,treatment=mode,pressure=flag,delta=sha(src.with_suffix('.delta')),original=checksum)
    save(e/'work'/(key+'.json'),dict(issued=stamp(),until=until,jobs=jobs,roles={k:v['treatment']for k,v in choices.items()},
        conditions=choices,input_sha=tokens,panel='cadencepool',extra_design=sha(house),origins=origins,versions={build:m['dll']},
        driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),
        audit={k:sha(here/k)for k in ['clock_donors.py','delta_contrast.py','async_wait_review.py']},
        purpose='Time-only transfer. Eight observed target tapes, fixed scalar and two unrelated donor traces, 24 cold processes in reverse-order pairs. First position difference and core distance by four starts. No target timing in treatment, no state copied, no retuning, no formal training.'))
    print('LOCKED donor tests',len(jobs),sum(int(cmd[cmd.index('--frames')+1])for cmd in jobs))
def analyze(key,out):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');file=e/'work'/(slug(key)+'.json')
    plan=read(file);records=[];summaries={}
    must(all(sha(here/k)==v for k,v in plan['audit'].items()),'analysis')
    for job in plan['jobs']:
        name=job[0];condition=plan['conditions'][name];s=condition['source'];mode=condition['treatment']
        x=Trace(e/'实验'/s/'slot01');q=e/'实验'/name;y=Trace(q/'slot01');m=y.spec['options']['extra']['LAB_DELTA_TEST']
        donor=plan['origins']['normal'if mode=='fixed'else mode]
        ref=Trace(e/'实验'/donor['observed']/'slot01')
        must(sha(ref.slot/'meter-000.f64')==donor['source']and sha(x.slot/'meter-000.f64')==condition['original'],'reference')
        tape=Path(job[-1]);series=tape.with_suffix('.delta')
        must(sha(series)==condition['delta']and sha(tape)==plan['input_sha'][name]and series.read_bytes()==ref('unscaled')[:x.num].astype('<f4').tobytes(),'original cadence')
        must(x.spec['case']['request']['seed']!=ref.spec['case']['request']['seed'],'donor identity')
        tapetest(y,tape)
        r,details=service(q);must(r['controlled_inputs']==r['callback_count']and not r['sentinels']['query_faults'],'safety')
        obs=describe(y,mode,read(d/'builds'/job[job.index('--build')+1]/'calls.json')['sequence'])
        proof=validate_interval_log(y.slot/'delta-test.bin',np.fromfile(series,'<f4'),y.num,m,table(y.slot/'domain-000.tsv')['dtCalls'])
        row=criteria(x,y)
        row.update(name=name,mode=mode,source=s,case=condition['case'],inputs=y.num,terminal=y.end['terminal'],clock=proof,
                   pressure=r['resources']['pressure'],reference_pressure=condition['pressure'],control_issues=obs['unconfirmed'])
        records.append(row)
    for mode in ('fixed','normal','mirror'):
        relevant=[v for v in records if v['mode']==mode]
        must(len(relevant)==8 and len(set(v['source']for v in relevant))==8,'donor assignments')
        stats=defaultdict(list)
        for r in relevant:stats[r['case']].append(r['position_prefix'])
        summaries[mode]=dict(measured=sum(r['inputs']for r in relevant),prefix_by_start={k:statistics.mean(a)for k,a in stats.items()},
             mean_position=statistics.mean(v['position_prefix']for v in relevant),core=statistics.mean(v['core_distance']for v in relevant),
             room_agreement=sum(r['room_arrival_agreement']for r in relevant),end_agreement=sum(r['match_endpoint']for r in relevant),
             flagged=sum(bool(v['pressure']or v['reference_pressure']or v['control_issues'])for v in relevant))
        print(mode,summaries[mode])
    save(e/'核验'/(slug(out)+'.json'),dict(rows=records,summary=summaries,source=sha(file),code=sha(Path(__file__)),
          qualification='Timing profiles only. No transfer claim across games or learned policies. Pressure at a reference affects all arms.'))
if __name__=='__main__':
    if sys.argv[1]=='plan':register(sys.argv[2],sys.argv[3],float(sys.argv[4]))
    else:analyze(*sys.argv[1:3])
