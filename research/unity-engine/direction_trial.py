"""Measure actual reads in the action path, without changing any button or return value."""
from engine_run import *
from journal_trial import options
from time_review import Trace,table
from verify_press_contract import stream
from press_contract import audit,single
from availability_trial import config
from dash_effect import digest_pair,matches
from decision_pass import prepare,strict_int
from service_review import service
from split_review import delivery
from session_health import lane
from width_trials import decision,steady
from fidelity import tapetest
from collections import Counter,defaultdict
from itertools import combinations
import numpy as np

def methods():
    return {k:sha(here/k)for k in ('direction_trial.py','build_direction.py','support/DirectionObserver.cs.in','input_readers.py','InputReferences.cs',
        'double_exposure.py','precision_review.py','width_trials.py','engine_run.py','resources.py','capacity.py','early_warning.py',
        'envelope.py','suite.py','evidence.py','time_review.py','fidelity.py','press_contract.py','verify_press_contract.py','availability_trial.py',
        'decision_pass.py','service_review.py','split_review.py','session_health.py','dash_effect.py','prefix_gate.py','journal_trial.py')}
def plan(tag,build,discovery,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');base=e/'work'
    p=base/(slug(tag)+'.json');b=d/'builds'/slug(build);q=read(b/'scope.json')
    must(time.time()<until<=time.time()+86400 and not p.exists()and q['script']==sha(here/'build_direction.py')and q['file']==sha(here/'support/DirectionObserver.cs.in')
          and q['program']==sha(b/'bin/SkulGym.dll'),'diagnostic identity')
    study=e/'核验'/(slug(discovery)+'.json');v=read(study)
    must(v['scanner']==q['inventory']and v['code']==sha(here/'double_exposure.py'),'registered discovery')
    source=v['conditions']['long_castle']['files']
    targets=[(k,x)for k,r in source.items()for x in r['events']if x['sensitive']]
    must(len(targets)==1,'one previously observed event')
    origin,event=targets[0];other=sorted(k for k in source if k!=origin)[0]
    must(event['key']==0 and event['second']==1463 and not event['reset']and event['observed'],'registered left key event')
    epochs={};jobs=[];roles={};hashes={}
    for label,name in [('reference',origin),('alternate',other)]:
        h=e/'实验'/name;x=source[name];ep=h/'epoch-000.tsv'
        must(sha(ep)==x['epoch']and float(table(ep)['unscaledStart'])==x['origin']and sha(h/'meter-000.f64')==x['ledger'],'clock identity')
        epochs[label]=dict(source=name,start=x['origin'],epoch=x['epoch'],record=x['ledger'])
    t=Trace(e/'实验'/origin)
    must(t.spec['options']['case']=='castle'and t.spec['options']['mode']=='auto'and t.slot.joinpath('admission.json').is_file()and
          read(t.slot/'admission.json')['dll']==q['base'],'real autonomous actions')
    tape=t.recording/'actions.bin';n=event['second']+181;digest=sha(tape);tapetest(t,tape)
    order=[('castle',k)for k in ('reference','alternate','alternate','reference')]+[(c,'own')for c in ('castle','mirror','mirror','castle')]
    for i,(scene,k)in enumerate(order):
        label=slug(f'{tag}_{i:02d}');fixed=k!='own'
        mode=dict(config()if fixed else options('both'),LAB_DIRECTION_EPOCH=repr(epochs[k]['start'])if fixed else'own')
        cmd=[label,'--mode','full'if fixed else'auto','--threads','1','--build',build,'--case',scene,'--frames',str(n if fixed else 38400),
             '--batch','960','--extra',json.dumps(mode,separators=(',',':'))]
        if fixed:cmd+=['--tape',str(tape)];hashes[label]=digest
        roles[label]=k;jobs.append(cmd)
    attr=methods()
    save(p,dict(issued=stamp(),until=until,discovery=sha(study),versions={build:q['program']},design=sha(e/'基准/design02.json'),
        guard=attr['resources.py'],capacity=attr['capacity.py'],driver=attr['engine_run.py'],audit=attr,instrument=sha(b/'scope.json'),
        epochs=epochs,event=event,roles=roles,jobs=jobs,input_sha=hashes,
        aim='Was the one sensitive directional double-press read by the managed action branch in a new replay? Distinguish recorded events, reads, flags, time and state divergence. No game result or policy effect is inferred from a key flag.'))
    print('FROZEN DIRECTIONS',n,len(jobs),roles)

def parse_calls(lines,first,n,flags):
    must(lines[0].split()==['first','left','right','unbound','invalid']and lines[2].split()==['tick','axis','lag','reads','positive'],'schema')
    frame,ls,rs,unknown,invalid=map(int,lines[1].split())
    must(first==frame and ls==rs==1 and min(unknown,invalid)>=0,'scope')
    seen=set();counts=Counter(unbound=unknown,invalid=invalid)
    observed=defaultdict(Counter)
    for raw in lines[3:]:
        i,k,lag,access,positive=map(int,raw.split())
        must(0<=i<n and k in [0,1]and lag in [0,1]and access>0 and 0<=positive<=access and (i,k,lag)not in seen,'reader identity')
        seen.add((i,k,lag))
        truth=bool(flags[i]&(1<<k))
        wrong=access-positive if truth else positive
        counts.update(calls=access,positive=positive,conflicts=wrong,next_frame=access*lag)
        observed[i,k].update(calls=access,true=positive,next_frame=access*lag,conflicts=wrong)
    counts['locations']=len(observed)
    for i,tag in enumerate(flags):
        for k in range(2):
            if tag&(1<<k):
                counts['flagged']+=1
                counts['flagged_with_read']+=int((i,k)in observed)
                counts['flagged_true']+=int(bool(observed.get((i,k),{}).get('true')))
    return counts,observed
def examine(p,s,cmd):
    e=envroot('SKUL_EVIDENCE');k=cmd[0];h=e/'实验'/k/'slot01'
    path=e/'work'/(k+'_batch.json');a=e/'work'/(k+'_batch-receipts')/(k+'.json')
    r=read(a);screen=read(e/'work'/(p.stem+'-decisions')/(k+'.json'))
    must(read(path)['owner']==sha(p)and read(path)['jobs']==[cmd]and screen['qualified']and
         read(a.parent/'protocol.json')['protocol']==sha(path)and not r['exit']and all(sha(h.parent/file)==v for file,v in r['hashes'].items()),'receipts')
    t=Trace(h);z,_=service(h.parent);role=s['roles'][k];fixed=role!='own';scene=cmd[cmd.index('--case')+1]
    d=delivery(t);l=lane(h,1,False);meta=table(h/'epoch-000.tsv')
    must(t.spec['case']==read(e/'基准/design02.json')['cases'][scene]and t.spec['options']['extra']==json.loads(cmd[cmd.index('--extra')+1])and
        z['callback_count']==t.num and z['programs']==list(s['versions'].values())and meta['frames']==t.num and not meta['previous'],'session')
    clock=s['epochs'][role]['start']if fixed else float(meta['unscaledStart'])
    v=audit(stream(t),threshold=.5,precision='binary32',inclusive=False,origin=clock,frequency=60)
    trace=h/'direction.tsv';counts,events=parse_calls(trace.read_text('utf-8-sig').splitlines(),int(t('unity')[0]),t.num,strict_int(t('inputDouble')))
    flags=dict(inputs=sum(val for item,val in d.items()if not item.startswith('raw_')),pressure=z['resources']['pressure'],queries=z['sentinels']['query_faults'],
       stalled=l['metrics']['stalled'],wrong_time=v['sensitivity']['round_end_timestamp'],historical=v['counts']['flag_mismatch'],
       scope=counts['invalid'],unexpected_read=counts['conflicts'],incomplete=int(not v['complete']))
    target=None
    if fixed:
        tape=Path(cmd[cmd.index('--tape')+1]);must(sha(tape)==s['input_sha'][k],'input');tapetest(t,tape)
        j=s['event']['second'];i=s['event']['first'];b=s['event']['key']
        if t.num!=j+181:flags['short']=1
        if t.num>j:
            stamps=[float(t('pressedAt'+str(b))[idx])for idx in (i,j)]
            pressed=[bool(int(t('pressed')[idx])&(1<<b))for idx in (i,j)]
            target=dict(stamps=stamps,elapsed=single(stamps[1]-stamps[0]),pressed=pressed,
                double=bool(int(t('inputDouble')[j])&(1<<b)),consumption=dict(events.get((j,b),{})),room=int(t('room')[j]))
            if not all(pressed):flags['no_test_presses']=1
    else:
        own=prepare(h)
        if any(own['issues'].values())or any(own['alignment'].values())or not own['terminal_connected']or t.facts()['checks']['proposed_diff']:flags['alignment']=1
    return dict(tag=k,case=scene,role=role,clock=clock,original=float(meta['unscaledStart']),inputs=t.num,terminal=t.end['terminal'],flags=flags,exceptions=l['types'],
        marks=counts,observed=v,target=target,receipt=sha(a),meter=sha(h/'meter-000.f64'),reader=sha(trace)),t

def launch(name):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');p=e/'work'/(slug(name)+'.json');s=read(p)
    path=e/'work'/(name+'-decisions');path.mkdir()
    for i,cmd in enumerate(s['jobs']):
        k=slug(cmd[0]);n=int(cmd[cmd.index('--frames')+1])
        def check():
            must(time.time()<s['until'] and s['audit']==methods()and not(e/'实验'/k).exists(),'frozen assignment')
            for h in (e,d,envroot('SKUL_REGISTER')):must(not(h/'STOP').exists(),'stopped')
            must(sha(envroot('SKUL_REGISTER')/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'formal pause')
            must(not any((v.info['name']or'').lower()=='skul.exe'for v in psutil.process_iter(['name'])),'active outside game')
            b=d/'builds'/slug(next(iter(s['versions'])))
            must(sha(b/'scope.json')==s['instrument']and sha(b/'bin/SkulGym.dll')==next(iter(s['versions'].values())),'binary')
            if '--tape'in cmd:must(sha(Path(cmd[cmd.index('--tape')+1]))==s['input_sha'][k],'fixed input')
        x=steady(check,lambda:decision(d,e,1,1408,n),10,2)
        save(path/(k+'.json'),x)
        if not x['qualified']:print('HELD',k,flush=True);return
        check()
        print('START',i,k,stamp(),flush=True)
        batch=k+'_batch'
        save(e/'work'/(batch+'.json'),dict(s,jobs=[cmd],owner=sha(p),position=i))
        job=subprocess.run([sys.executable,'-B','-u',str(here/'suite.py'),batch],cwd=here,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        (path/(k+'.out')).write_bytes(job.stdout+job.stderr)
        if job.returncode or ('PASS COMPLETE '+batch+' ').encode()not in job.stdout:
            print('INCOMPLETE',k,(job.stdout+job.stderr)[-500:].decode(errors='replace'));return
        r,t=examine(p,s,cmd);save(path/(k+'.checks.json'),r)
        print('PASS',k,r['inputs'],dict(r['marks']),flush=True)
        if any(r['flags'].values()):print('WITHHELD',k,r['flags']);return
    print('PASS COMPLETE',name,len(s['jobs']),stamp())
def review(name,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    must(methods()==s['audit'],'registered method')
    series=[];paired=[];reports=defaultdict(Counter);traces={};j=s['event']['second']
    for cmd in s['jobs']:
        r,t=examine(p,s,cmd);label=cmd[0]
        must(r==read(p.parent/(p.stem+'-decisions')/(label+'.checks.json')),'same calculation')
        series.append(r)
        if r['target']:traces[label]=t
        mode='fixed'if r['target']else r['case']
        reports[mode].update(r['marks']);reports[mode].update(inputs=r['inputs'],processes=1,failed=int(any(r['flags'].values())))
    for a,b in combinations(traces,2):
        left=traces[a];right=traces[b];n=min(left.num,right.num)
        x=digest_pair(left,right,n)
        paired.append(dict(a=a,b=b,pre=matches(x,j+1,True),complete=matches(x,j+181),comparison=x))
    save(e/'核验'/(slug(out)+'.json'),dict(plan=sha(p),code=sha(Path(__file__)),reports=reports,records=series,pairs=paired,
        scope='Read counts in the instrumented managed action path only. Static references elsewhere, time precision, branch activation, raw presses and downstream effect are distinct. A new replay can never add missing instrumentation to the earlier run.'))
    print('COUNTS',{k:dict(v)for k,v in reports.items()})
    print('TARGETS',[r['target']for r in series if r['target']])
    print('PAIRS',sum(q['pre']for q in paired),sum(q['complete']for q in paired))
if __name__=='__main__':
    if sys.argv[1]=='launch':launch(sys.argv[2])
    else:review(*sys.argv[1:3])
