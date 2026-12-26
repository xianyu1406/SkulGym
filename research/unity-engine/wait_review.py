"""Match observed wait decisions to scene readiness. Do not infer unobserved calls."""
from observe_waits import *
from entry_clock_review import monitor,extract,drift
from load_intervals import parse as intervals
from scene_trace import state,read_stream
from wait_elapsed import validate as elapsed
from route_prefix import compare,at_prefix
from engine_only_review import projection

def bindings():
    return {k:sha(here/k)for k in ('wait_review.py','observe_waits.py','wait_elapsed.py',
           'test_wait_elapsed.py','load_intervals.py','support/WaitVisits.cs.in','entry_clock_review.py','scene_trace.py')}
def freeze(tag,target):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(tag)+'.json');v=read(f)
    must(v['methods']==source()and v['code']==gate_basis()and not(f.parent/(tag+'-receipts')).exists(),'plan')
    save(e/'核验'/(slug(target)+'.json'),dict(created=stamp(),plan=sha(f),review=bindings(),
       hypothesis='At the existing pre-action loading assignment, the repeated hybrid trial had one fewer observed pre-action random-state change than the paced reference. Check if the last observed wait poll releases one Update earlier relative to first poll and/or first observed map availability. Store clock inputs and real boolean returns. No state writes and no assumptions about unknown waits. Non-recurrence is a negative result. Observed association alone cannot name the cause.'))
    print('FROZEN',target)
def outcome_map(t):
    path=t.slot/'scene-delivery.bin';proof,events=read_stream(path.read_bytes())
    raw=[r for r in events if r.step==0];a=next(i for i,r in enumerate(raw)if r.kind==4);z=next(r for r in raw if r.kind==6)
    zero=raw[0].frame;changes=[];last=None
    for r in raw[a:]:
        s=state(r)
        if s!=last:changes.append([r.kind,r.frame-zero,s]);last=s
    return dict(identity=sha(path),begin=zero,loading=raw[a].frame-zero,entered=z.frame-zero,first=raw[-1].frame-zero,
        sequence_length=len(changes),final_state=state(raw[-1]),arrival_state=state(z),last_changes=changes[-8:])

def review(tag,frozen,result):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');p=e/'work'/(slug(tag)+'.json');s=read(p)
    book=p.parent/(tag+'-receipts');f=e/'核验'/(slug(frozen)+'.json');v=read(f)
    origin=e/'work/pacer_test26.json';old=read(origin)
    must(v['plan']==sha(p)==read(book/'protocol.json')['protocol']and v['review']==bindings()and s['methods']==source()
         and old['cases']==s['cases']and s['prior']==sha(origin)and gate_basis()==s['code']and s['scripts']==checked_sources(),'version')
    build=next(iter(s['versions']));sig=s['versions'][build]
    must(sha(d/'builds'/build/'bin/SkulGym.dll')==sig,'program')
    rows=[];traces=[];comparisons=[]
    ref=Trace(e/'实验'/s['cases'][0]['source']/'slot01');acts=ref.recording/'actions.bin'
    for i,job in enumerate(s['jobs']):
        k=job[0];arm=s['assignments'][k];q=book/(k+'.json');rx=read(q);h=e/'实验'/k
        must(rx['exit']==0 and len(rx['hashes'])==4 and all(sha(h/n)==val for n,val in rx['hashes'].items()),'files')
        cfg=read(h/'manifest.json');opt=cfg['options']['extra'];a,b=KEYS[arm]
        must(s['inputs'][k]==sha(acts)and cfg['case']==ref.spec['case']and
            opt==json.loads(job[job.index('--extra')+1])and opt['LAB_RESET_CLOCK']==a and opt['LAB_WAIT_SETUP']==b and
            opt['LAB_WAIT_EVIDENCE']=='record'and opt['LAB_LOAD_TEST']=='passive','exposure')
        m,ts=inspect_one(h,acts,sig,1,1600);t=ts[0]
        must(m['finished']and not m['alarms']and not m['page_growth']and not drift(t,ref),'readiness')
        inv=extract(t,'passive');raw,metrics=monitor(t,a,inv)
        ready=intervals((t.slot/'load-intervals.bin').read_bytes())
        stream=t.slot/'wait-visits.bin';samples=elapsed(stream.read_bytes(),raw['initialReal']if a=='simulation'else None)
        stamp0=outcome_map(t);first=at_prefix(t,t.num)
        must(samples['begin']==ready['first']==stamp0['begin'] and samples['end']==ready['last']and
             stamp0['first']==metrics['frames']==samples['end']-samples['begin'] and first['initial_rng']==stamp0['final_state'],'handoff')
        first_available=next((r['offset']for r in ready['spans']if r['missing']==0),None)
        closed=[part for x in samples['items']for part in x['segments']if part['released']is not None]
        final=max(closed,key=lambda part:part['released'])if closed else {}
        release=final.get('released')
        timing=dict(first_available=first_available,last_release=release,last_interval=final.get('intervals'),
            release_from_readiness=release-first_available if release is not None and first_available is not None else None,
            enter_from_readiness=stamp0['entered']-first_available if first_available is not None else None)
        rows.append(dict(label=k,role=arm,meter=first['meter'],receipt=sha(q),wait_log=sha(stream),results=m,
           waits=samples,boundary=stamp0,metrics=metrics,relation=timing,input_digest=first['input_sha']))
        print(arm,metrics['frames'],'states',stamp0['sequence_length'],'polls',samples['polls'],
              'misses',samples['predictions_wrong'],'offsets',timing,flush=True)
        traces.append(t)
    for i,j in combinations(range(len(rows)),2):
        if rows[i]['role']!=rows[j]['role']:continue
        comparisons.append(dict(arm=rows[i]['role'],summary=projection(traces[i],traces[j]),
             observed=compare(traces[i],traces[j],1600)))
    must(len(rows)==10 and len(comparisons)==5 and len({z['input_digest']for z in rows})==1,'coverage')
    save(e/'核验'/(slug(result)+'.json'),dict(source=sha(f),version=bindings(),program=sig,records=rows,pairs=comparisons,
       scope='Read-only associations between marked wait lifetimes and events. Does not count every invocation of a random generator or prove that the measured wait is responsible for the next state. All exposure and interruptions reported separately.'))
if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze(*sys.argv[2:4])
    else:review(*sys.argv[1:4])
