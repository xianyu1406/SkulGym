"""Bound measurement layers. State capture, a policy call, and logging are separate."""
from __future__ import annotations
from capacity import needed_disk
from timelines import *
from engine_run import Guard,stamp,shutil,time
from collections import defaultdict
MODES=('engine','read','plan','full','auto')
def plan(key,build,threads,options,group,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    slug(key);slug(build)
    must(0<len(group)<=16 and 0<=threads<=4 and time.time()<until<=time.time()+86400,'bounds')
    presets=read(e/'基准/design02.json')
    schedule=[];clips=[];storage=0
    for i,(case,source,n) in enumerate(group):
        folder=e/'实验'/slug(source)
        tape=folder/'slot01/actions.bin'
        must(0<n<=120000 and 4*n<=tape.stat().st_size,'no extrapolation')
        ref=read(folder/'manifest.json');s=read(folder/'safety.json')
        must(ref['case']==presets['cases'][case]and s['save_unchanged']and not s['faults']and s['no_clients']and s['original_binaries_unchanged'],'source conditions')
        # Shift ordering across scenarios to reduce confounding with cache/heat.
        idx=2*i%len(MODES);roles=MODES[idx:]+MODES[:idx]
        clips.append(dict(source=source,sequence=i,requested=n,case=case,order=roles,tape=sha(tape)))
        for role in roles:
            name=slug(f'{key}_{i:02d}_{role}')
            extra={**options,'LAB_CALLBACKS':'1','LAB_DETAIL':'1','LAB_BODY':'1','LAB_RANDOM':'1',
                   'PILOT_DECISION_LOG':'yes'if role in ('auto','full')else'no'}
            params=[name,'--case',case,'--mode',role,'--threads',str(threads),'--frames',str(n),'--batch','960',
                    '--build',build,'--extra',json.dumps(extra,separators=(',',':'))]
            if role!='auto':params+=['--tape','@runs/'+source+'/slot01/actions.bin']
            schedule.append(params)
            storage+=needed_disk(n,960,1,1)
    must(shutil.disk_usage(e).free//2**20>storage+Guard().data_disk,'space')
    record=dict(driver=sha(Path(__file__).with_name('engine_run.py')),guard=sha(Path(__file__).with_name('resources.py')),
       capacity=sha(Path(__file__).with_name('capacity.py')),versions={build:sha(d/'builds'/build/'bin/SkulGym.dll')},design=sha(e/'基准/design02.json'),
       until=until,issued=stamp(),jobs=schedule,fixtures=clips,code=sha(Path(__file__)),
       purpose='Diagnostic strata on fixed commands and separate closed-loop gameplay. All strata retain callback/input auditing, telemetry and boundary status. No training.')
    save(e/'work'/(key+'.json'),record)
    print('FROZEN',len(group),len(schedule),storage,'MiB worst-case log projection')

def review(key,target):
    folder=envroot('SKUL_EVIDENCE');spec=read(folder/'work'/(slug(key)+'.json'))
    rows=[];coverage=[];alignment=[]
    for block in spec['fixtures']:
        part={}
        script=folder/'实验'/block['source']/'slot01/actions.bin'
        must(sha(script)==block['tape'],'input change')
        for role in block['order']:
            name=slug(f"{key}_{block['sequence']:02d}_{role}")
            d=folder/'实验'/name;t=Trace(d/'slot01')
            q=result(d);opt=t.spec['options'];f=launch_record(t);stats=t.facts();perf=stats['timing']
            must(t.end['mode']==role and t.end['case']==block['case']and t.num<=block['requested'],'scope')
            if role!='auto':tapetest(t,script)
            must(proof(t.slot)['complete'],'callback')
            row=dict(tag=name,case=t.end['case'],role=role,frames=t.num,duration=t.end['wall'],start=t.end['startup'],reset=t.end['reset'],
                inclusive=q['cold_rate'],active=q['rate'],logical=f['logic_rate'],nominal=q['rate']/60,
                p95=f['p95_us'],p99=f['p99_us'],mean=stats['wall_us'],cpu_10k=stats['cpu_10k'],
                rest=perf['outside']['mean'],observe=perf['observe']['mean'],plan=perf['decide']['mean'],record=perf['record']['mean'],
                full_controller=perf['agentTotal']['mean'],io_ms=stats['reply_ms']['median'],
                private=q['resource']['peak_private']['1'],sampled=stats['checks'],terminal=stats['end'],
                endpoint=f['endpoint'],gc=stats['gc'],slices={k:j['mean']for k,j in stats.get('slices',{}).items()})
            rows.append(row);part[role]=(row,t)
        fixed=[part[z][1]for z in ('engine','read','plan','full')]
        first=min(x.num for x in fixed)
        common={}
        for a,b in itertools.combinations(fixed,2):
            p=paired(a,b);must(p['commands']['mask']['changed']==0,'inputs')
            alignment.append(dict(case=block['case'],a=a.end['mode'],b=b.end['mode'],matched=first,first_different=p['observations']['first'],
                first_rng=p['groups']['random']['first'],endpoint_mismatch=sum(not v for v in p['endpoint'].values())))
        for t in fixed:common[t.end['mode']]=first*t.frequency/(t('endstamp')[first-1]-t('stamp')[0])
        coverage.append(dict(case=block['case'],shared_input_count=first,common_rates=common))
        print(block['case'],first,[(z,round(part[z][0]['active'],2))for z in MODES])
    by={k:{f:statistics.median(r[f]for r in rows if r['role']==k)for f in
        ('active','inclusive','logical','nominal','p95','p99','mean','cpu_10k','private','observe','plan','record','start','reset')}for k in MODES}
    dest=folder/'核验'/slug(target);dest.mkdir()
    save(dest/'layers.json',dict(scenarios=coverage,summary=by,rows=rows,paired=alignment,study=sha(folder/'work'/(key+'.json')),analysis=sha(Path(__file__))))
    print('PASS measured layers',len(rows))
if __name__=='__main__':review(*sys.argv[1:3])
