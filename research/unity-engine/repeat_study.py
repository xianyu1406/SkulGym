"""Hold timing crossover. Offline readback and private fixed-input jobs only.
No game outcomes, qualification criteria or original records are edited.
"""
from engine_run import *
from availability_trial import config,state,modify
from repeat_review import predict,epoch
from time_review import Trace
from service_review import service
from split_review import delivery
from session_health import lane
from fidelity import tapetest
from dash_effect import digest_pair,matches
from decision_pass import strict_int
from press_contract import single
from width_trials import decision,steady
from collections import Counter,defaultdict
import numpy as np
import random

ARMS=('local','recorded')
def manifest():
    names=['repeat_study.py','build_repeat.py','repeat_contract.py','repeat_review.py','press_contract.py','support/RepeatObserver.cs.in',
        'prefix_gate.py','dash_effect.py','availability_trial.py','journal_trial.py','service_review.py','fidelity.py','decision_pass.py',
        'time_review.py','key_review.py','split_review.py','width_trials.py','engine_run.py','resources.py','capacity.py','early_warning.py',
        'session_health.py','suite.py','envelope.py','contact_review.py']
    return {k:sha(here/k)for k in names}
def orders(cases,focused):
    rng=random.Random('Matched key hold crossover in private sessions')
    names=sorted(cases);rng.shuffle(names);result=[]
    for name in names:
        roles=['idle']+(['before','ready']if name in focused else [])
        rng.shuffle(roles)
        forward=[]
        for role in roles:
            arms=list(ARMS);rng.shuffle(arms)
            forward.extend((name,role,arm)for arm in arms)
        result+=forward+forward[::-1]
    return result
def plan(tag,name,until,pilot=None,ident='ready_results25',check='repeat_gap26',complete='ready_complete25'):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');root=e/'work'
    evidence=e/'核验';p=root/(slug(tag)+'.json');b=d/'builds'/slug(name)
    must(time.time()<until<=time.time()+86400 and not p.exists(),'new plan')
    f=evidence/(slug(ident)+'.json');g=evidence/(slug(check)+'.json');h=root/(slug(complete)+'.json')
    a=read(f);z=read(g);s=read(h);build=read(b/'scope.json')
    must(build['script']==sha(here/'build_repeat.py') and build['source']==sha(here/'support/RepeatObserver.cs.in')and
        sha(b/'bin/SkulGym.dll')==build['library']and build['input']==sha(d/'content/Skul_Data/Managed/InControl.dll'),'exact instrument')
    must(sha(f)==z['source']and sha(h)==z['protocol']==a['protocol']and build['reference']==next(iter(s['versions'].values()))and
        all(sha(here/j)==v for j,v in z['code'].items()),'grounded in frozen trials')
    qualified=None;focus=[];sources={};panel=None;fingerprint=None
    if pilot:
        pp=evidence/(slug(pilot)+'.json');pilot_result=read(pp)
        must(pilot_result['phase']=='pilot'and pilot_result['qualified']and pilot_result['program']==build['library']and
             pilot_result['methods']==manifest(),'pilot checks')
        qualified=dict(name=pilot,digest=sha(pp))
        focus=[k for k,r in z['details'].items()if r['category']=='only_repeat']
        must(len(focus)==2 and len(z['details'])==10,'original discovery block')
        queue=orders(z['details'],focus);panel=s['panel'];fingerprint=s['extra_design']
        for case,record in a['selection'].items():
            src=e/'实验'/record['label']/'slot01'
            must(sha(src/'meter-000.f64')==record['proof']['meter']and not read(src/'e000/entry.json')['held'],'observed source')
            t=Trace(src);series=strict_int(t('mask'));j=record['edge'];lookup={}
            for cmd in s['jobs']:
                if cmd[cmd.index('--case')+1]!=case:continue
                role=s['roles'][cmd[0]];tape=Path(cmd[cmd.index('--tape')+1])
                must(sha(tape)==s['input_sha'][cmd[0]]and tape.read_bytes()==modify(series[:j+4].astype('<i4'),j,role).tobytes(),'same press')
                if role in lookup:must(lookup[role]==str(tape),'single tape per arm')
                lookup[role]=str(tape)
            sources[case]=dict(episode=record['label'],start=epoch(t)[0],stamp=epoch(t)[2],meter=record['proof']['meter'],
                 witness=record['proof']['raw'],edge=j,frames=j+4,roles=lookup)
    else:
        sample='steady_fixed26_00_w1'
        t=Trace(e/'实验'/sample/'slot01');path=t.recording/'actions.bin'
        must(not read(t.folder/'entry.json')['held']and t.num==6000 and t.spec['options']['case']=='tree'and
             read(t.slot/'admission.json')['dll']==build['reference'],'pilot trace')
        sources['tree']=dict(episode=sample,start=epoch(t)[0],stamp=epoch(t)[2],meter=sha(t.slot/'meter-000.f64'),
                             frames=6000,roles={'idle':str(path)})
        queue=[('tree','idle',r)for r in ARMS]
    jobs=[];roles={};tapes={}
    for i,(k,r,v)in enumerate(queue):
        q=slug(f'{tag}_{i:02d}');src=sources[k];tape=Path(src['roles'][r])
        must(tape.is_relative_to(e)and tape.stat().st_size==src['frames']*4,'input extent')
        flags=dict(config(),LAB_REPEAT_CLOCK=v,LAB_REPEAT_ORIGIN=repr(src['start']))
        cmd=[q,'--case',slug(k),'--threads','1','--mode','full','--frames',str(src['frames']),'--batch','960',
             '--build',name,'--extra',json.dumps(flags,separators=(',',':')),'--tape',str(tape)]
        if panel:cmd+=['--panel',panel]
        must(not(e/'实验'/q).exists(),'observation exists')
        jobs.append(cmd);roles[q]=dict(case=k,action=r,clock=v);tapes[q]=sha(tape)
    o=manifest()
    save(p,dict(issued=stamp(),until=until,guard=o['resources.py'],capacity=o['capacity.py'],driver=o['engine_run.py'],
       versions={name:build['library']},instrument=sha(b/'scope.json'),design=sha(e/'基准/design02.json'),panel=panel,extra_design=fingerprint,
       jobs=jobs,roles=roles,focus=focus,sources=sources,input_sha=tapes,audit=o,phase='crossover'if pilot else'pilot',
       approved=qualified,discovery=sha(g),reference=sha(f),earlier=sha(h),purpose='One hold-clock origin only. All arms retain the original method for controls. Record timestamp, private repeat deadlines, flags, sensor histories and delivery. Two repeats per original condition. Preserve failed prefixes. No win or speed claim.'))
    print('FROZEN HOLD',len(jobs),focus,sum(int(q[q.index('--frames')+1])for q in jobs))

def precheck(e,d,s,j):
    must(time.time()<s['until']and manifest()==s['audit'],'expired or changed')
    for root in (e,d,envroot('SKUL_REGISTER')):must(not(root/'STOP').exists(),'hold requested')
    must(sha(envroot('SKUL_REGISTER')/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'prior work paused')
    must(not any((p.info['name']or'').lower()=='skul.exe'for p in psutil.process_iter(['name'])),'existing game')
    must(not(e/'实验'/j[0]).exists(),'reissue')
    b=d/'builds'/slug(j[j.index('--build')+1])
    must(sha(b/'scope.json')==s['instrument']and sha(b/'bin/SkulGym.dll')==next(iter(s['versions'].values())),'instrument')
    if s['approved']:must(sha(e/'核验'/(slug(s['approved']['name'])+'.json'))==s['approved']['digest'],'pilot')
    must(j[j.index('--mode')+1]=='full'and j[j.index('--threads')+1]=='1'and '--slots'not in j and '--repeats'not in j,'single cold replay')
    source=s['sources'][s['roles'][j[0]]['case']]
    path=Path(j[j.index('--tape')+1])
    must(path.is_relative_to(e)and sha(path)==s['input_sha'][j[0]]and int(j[j.index('--frames')+1])==source['frames']<=6000,'scope')
def launch(key):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');p=e/'work'/(slug(key)+'.json');s=read(p)
    target=e/'work'/(key+'-admissions');target.mkdir()
    for i,j in enumerate(s['jobs']):
        label=slug(j[0]);n=int(j[j.index('--frames')+1])
        a=steady(lambda:precheck(e,d,s,j),lambda:decision(d,e,1,1408,n),10,2)
        save(target/(label+'.json'),dict(plan=sha(p),admission=a,at=stamp()))
        if not a['qualified']:print('HELD',label,flush=True);return
        precheck(e,d,s,j)
        batch=slug(label+'_batch')
        save(e/'work'/(batch+'.json'),dict(s,jobs=[j],owner=sha(p),position=i))
        print('START',i,label,stamp(),flush=True)
        t=time.perf_counter()
        run=subprocess.run([sys.executable,'-B','-u',str(here/'suite.py'),batch],cwd=here,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        (target/(label+'.out')).write_bytes(run.stdout+run.stderr)
        if run.returncode or ('PASS COMPLETE '+batch+' ').encode()not in run.stdout:
            print('INCOMPLETE',label,(run.stdout+run.stderr)[-400:].decode(errors='replace'));return
        h=e/'实验'/label
        safe=read(h/'safety.json')
        must(safe['admissions']==1 and not safe['faults']and safe['no_clients']and safe['save_unchanged']and
             safe['original_binaries_unchanged']and sha(h/'resources.jsonl')==safe['resources'],'safety')
        if any(v['pressure']or v.get('early')for v in (json.loads(x)for x in(h/'resources.jsonl').read_bytes().splitlines())):
            print('WITHHELD',label,'earlier reserve',flush=True);return
        print('PASS',i,label,read(h/'timing.json')['frames'],round(time.perf_counter()-t,2),flush=True)
    print('PASS COMPLETE',key,len(s['jobs']),stamp(),flush=True)
def measured(t,start):
    keys=('repeatRead','repeatDuplicate','repeatMixed','repeatTime','repeatReadFrame','repeatWriteFrame')
    must(set(keys)<=set(t.at),'missing input time channels')
    initial,interval=single(.8),single(.1)
    reported=[t('deadline'+str(i))for i in range(18)]
    bad=Counter();sample=Counter()
    for i in range(18):
        bad['initial']+=int(np.count_nonzero(t('initialDelay'+str(i))!=initial))
        bad['delay']+=int(np.count_nonzero(t('nextDelay'+str(i))!=interval))
    reads=strict_int(t('repeatRead'));when=t('repeatTime')
    bad['scope']=int(np.count_nonzero(reads!=t('held')))
    bad['commit']=int(np.count_nonzero(t('repeatReadFrame')!=np.where(reads>0,t('inputTime'),-1)))
    bad['write']=int(np.count_nonzero(t('repeatWriteFrame')!=t('unityNext')))
    sample['written_one_tick_after_commit']=int(np.count_nonzero(t('repeatWriteFrame')==t('inputTime')+1))
    bad['duplicates']=int(np.count_nonzero(t('repeatDuplicate')))
    bad['multiple_values']=int(np.count_nonzero(t('repeatMixed')))
    bad['out_of_scope']=int(np.count_nonzero((reads==0)&(when!=-1)))
    def direct(j,clock,actual,x):
        if reads[j]:
            sample['sampled_time']+=1
            bad['timing']+=int(when[j]!=actual)
        for mask,v in clock.deadlines.items():
            sample['deadlines']+=1
            bad['deadline']+=int(v!=reported[mask.bit_length()-1][j])
    review,mask=predict(t,start,details=direct)
    bad['flags']=review['counts']['conflicts'];bad['unknown']=review['counts']['unknown']
    return dict(failures=bad,counts=review['counts'],readings=sample,first=review['first'])
def record(e,p,s,cmd,t0,program):
    label=cmd[0];root=e/'实验'/label;h=root/'slot01';t=Trace(h);r=s['roles'][label]
    rec=e/'work'/(label+'_batch-receipts')/(label+'.json');sealed=read(rec)
    parent=e/'work'/(label+'_batch.json')
    admit=e/'work'/(p.stem+'-admissions')/(label+'.json')
    must(read(admit)['plan']==sha(p)and read(admit)['admission']['qualified']and
        read(parent)['owner']==sha(p)and read(parent)['jobs']==[cmd]and
        read(rec.parent/'protocol.json')['protocol']==sha(parent)and sealed['exit']==0 and
        all(sha(root/k)==v for k,v in sealed['hashes'].items()),'execution receipts')
    u=s['sources'][r['case']];tape=Path(cmd[cmd.index('--tape')+1])
    must(sha(tape)==s['input_sha'][label]and t.spec['case']==t0.spec['case']and
         t.spec['options']['extra']==dict(config(),LAB_REPEAT_CLOCK=r['clock'],LAB_REPEAT_ORIGIN=repr(u['start']))and
         t.spec['options']['mode']=='full'and t.spec['options']['slots']==t.spec['options']['repeats']==t.spec['options']['threads']==1,'same treatment')
    tapetest(t,tape)
    q,_=service(root);z=delivery(t);l=lane(h,1,False)
    must(q['programs']==[program]and t.witness.is_file()and t.num==q['callback_count']and
        not read(t.folder/'entry.json')['held'],'instrument scope')
    local,unscaled,digest=epoch(t);start=u['start']if r['clock']=='recorded'else local
    check=measured(t,start)
    issues=dict(inputs=sum(v for k,v in z.items()if not k.startswith('raw_')),reserve=q['resources']['pressure'],
          query=q['sentinels']['query_faults'],coverage=int(t.num!=u['frames']),readings=sum(check['failures'].values()),
          stalled=l['metrics']['stalled'],inherited=int(t('inputLast')[0]!=0))
    action=r['action'];index=u.get('edge',t.num-1)-int(action=='before')
    n=u['frames'] if action=='idle'else index
    d=min(n,t.num)
    source=strict_int(t0('inputRepeat')[:d]);observed=strict_int(t('inputRepeat')[:d])
    mismatch=np.flatnonzero(source!=observed)
    same=all(np.array_equal(t(k)[:d],t0(k)[:d])for k in ('held','mask','inputLast'))
    fact=None;event=None;ok=None
    if s['phase']!='pilot':
        prefix=n+int(action!='idle')
        fact=digest_pair(t0,t,min(t.num,prefix))
        event=state(t,index)
        if not event or event['edge']!=(action!='idle')or event['ready']!=(action!='before')or event['cooldown']!=0:issues['action']=1
        if action=='idle'and (not event or event['within_three']or state(t,index-1)['within_three']):issues['unexpected_dash']=1
        ok=matches(fact,prefix,action!='idle')and not any(issues.values())
    return dict(**r,tag=label,started=local,other=unscaled,chosen=start,source=u['start'],readback=check,
         inputs=t.num,prefix=d,common_keys=same,mismatch=len(mismatch),first=int(mismatch[0])if len(mismatch)else None,
         ok=ok,flags=issues,event=event,comparison=fact,exceptions=l['types'],terminal=t.end['terminal'],
         meter=sha(h/'meter-000.f64'),witness=sha(t.witness),epoch=digest,admission=sha(admit),receipt=sha(rec)),t
def results(tag,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p);build=next(iter(s['versions'].values()))
    must(manifest()==s['audit'],'locked evidence program')
    totals=defaultdict(Counter);cases={};info={};assigned=defaultdict(list)
    for j in s['jobs']:assigned[s['roles'][j[0]]['case']].append(j)
    for case,jobs in assigned.items():
        src=s['sources'][case];ref=Trace(e/'实验'/src['episode']/'slot01')
        must(epoch(ref)[0]==src['start']and epoch(ref)[2]==src['stamp']and sha(ref.slot/'meter-000.f64')==src['meter'],'reference trace')
        if s['phase']!='pilot':must(sha(ref.witness)==src['witness'],'reference observations')
        traces=defaultdict(list);c=cases[case]={}
        for cmd in jobs:
            row,t=record(e,p,s,cmd,ref,build);info[cmd[0]]=row
            arm=row['clock'];g=totals[arm];u=row['readback']
            g.update(runs=1,frames=t.num,compared=row['prefix'],repeat_drift=row['mismatch'],different=int(row['mismatch']>0),
                     events=u['counts']['repeated'],equal=u['counts']['at_deadline'],unchecked=u['counts']['unknown'],
                     deadlines=u['readings']['deadlines'],timestamps=u['readings']['sampled_time'],
                     check_fails=int(any(row['flags'].values())),incomparable=int(not row['common_keys']))
            traces[arm,row['action']].append((row,t))
        if s['phase']=='pilot':continue
        for arm in ARMS:
            g=totals[arm]
            evidence=c[arm]={}
            for role in (('idle','before','ready')if case in s['focus']else('idle',)):
                (x,t),(v,a)=traces[arm,role]
                n=src['frames'];pair=digest_pair(t,a,min(t.num,a.num))
                eligible=matches(pair,n)and x['ok']and v['ok']
                evidence[role]=dict(ok=eligible,matched=[x['ok'],v['ok']],pair=pair,next_dash=[k['event']['next_dash']if k['event']else None for k in (x,v)])
            g['reference_pair_accepted']+=int(evidence['idle']['ok'])
            if case in s['focus']:
                g['focus_accepted']+=int(all(r['ok']for r in evidence.values()))
        print('MEASURED',case,[(k,[h for h,r in v.items()if not r['ok']])for k,v in c.items()],flush=True)
    must(len(info)==len(s['jobs'])and set(totals)==set(ARMS),'completeness')
    ready=all(not(v['check_fails']or v['incomparable'])and v['timestamps']>0 and v['deadlines']>0 for v in totals.values())
    save(e/'核验'/(slug(out)+'.json'),dict(program=build,protocol=sha(p),methods=manifest(),phase=s['phase'],qualified=ready,
        results=info,totals=totals,pairs=cases,focus=s['focus'],
        scope='Measured clock read, native deadlines and actual repeat flags. One case means two replicas per condition. Reuse of previously selected starts. Other state mismatch still rejects a branch. No policy change, no training, no claim about whole-game equivalence.'))
    print('AUDIT',ready,{k:dict(x)for k,x in totals.items()})
if __name__=='__main__':
    if sys.argv[1]=='launch':launch(sys.argv[2])
    else:results(*sys.argv[1:3])
