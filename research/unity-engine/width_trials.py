"""Bounded, adaptive post-maintenance scaling tests with independent per-client state checks.
All admissions use the historical Guard unchanged. No resident workers or automatic retries.
"""
from engine_run import *
from capacity import survey,needed_disk,ceiling
from service_review import service
from journal_trial import options
from decision_pass import prepare
from time_review import Trace
from session_health import lane
from split_review import delivery
from confirmation_review import price
from fidelity import tapetest
from scaling_witness import describe
from statistics import geometric_mean
from collections import Counter,defaultdict
from itertools import combinations
import numpy as np

def schedule(kind,limit=4,selected=3):
    must(1<=limit<=4,'lane limit')
    if kind=='fixed':return [['tree',6000,k]for k in [*range(1,limit+1),*range(limit,0,-1)]]
    if kind=='auto':
        order=list(range(1,limit+1))
        return [[case,38400,n]for case in ('castle','mirror')for n in (order+order[::-1]if case=='castle'else order[::-1]+order)]
    if kind=='long':
        must(1<selected<=limit,'previously measured parallel width')
        return [['castle',120000,k]for k in [1,selected,selected,1]]
    raise ValueError('phase')
def params(kind):return dict(options('both'),LAB_REPLICA='shared')
def job(tag,case,count,slots,build,kind):
    cmd=[slug(tag),'--mode','full'if kind=='fixed'else'auto','--case',case,'--build',build,'--threads','1','--slots',str(slots),
         '--repeats','1','--frames',str(count),'--batch','960','--extra',json.dumps(params(kind),separators=(',',':'))]
    if kind=='fixed':cmd+=['--tape','@runs/tree01/slot01/actions.bin']
    return cmd
def planning(tag,build,kind,until,previous=None,limit=4,selected=3):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(tag)+'.json')
    base=e/'基准/design02.json';m=d/'builds'/slug(build)/'manifest.json';x=read(m)
    must(time.time()<until<=time.time()+86400 and not f.exists()and x['dll']==sha(m.parent/'bin/SkulGym.dll')and
         x['dll']==read(e/'核验/rebuild14.json')['comparison']['second'],'selected program')
    qualification=None
    if kind!='fixed':
        predecessor=e/'核验'/(slug(previous)+'.json');s=read(predecessor)
        must(s['phase']==('fixed'if kind=='auto'else'auto')and s['program']==x['dll']and s['allowed']>=limit,'preceding admissible range')
        if kind=='long':must(selected==s['next_width'],'selected using measured combat exposure')
        qualification=dict(study=previous,identity=sha(predecessor))
    lane_info={i:sha(d/'instances'/str(i)/'prepared.json')for i in range(1,limit+1)}
    ids=[];roles={};tapes={}
    recording=e/'实验/tree01/slot01/actions.bin'
    if kind=='fixed':
        must(recording.stat().st_size>=6000*4 and read(recording.parent.parent/'manifest.json')['case']==read(base)['cases']['tree'],'frozen tape')
    policy=schedule(kind,limit,selected)
    for i,(case,n,lanes)in enumerate(policy):
        k=slug(f'{tag}_{i:02d}_w{lanes}');roles[k]=str(lanes)
        ids.append(job(k,case,n,lanes,build,kind))
        if kind=='fixed':tapes[k]=sha(recording)
        must(not(e/'实验'/k).exists(),'existing observation')
    save(f,dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
        design=sha(base),versions={build:x['dll']},lanes=lane_info,phase=kind,previous=qualification,allocation=policy,
        roles=roles,jobs=ids,input_sha=tapes,settings=params(kind),supplement=512 if kind=='fixed'else 1408,
        window_count=12,stable_count=2,
        audit={k:sha(here/k)for k in ('width_trials.py','journal_trial.py','service_review.py','decision_pass.py',
           'confirmation_review.py','split_review.py','session_health.py','scaling_witness.py','suite.py','early_warning.py','envelope.py',
           'fidelity.py','time_review.py','key_review.py','contact_review.py')},
        purpose='After maintenance: investigate up to four private clients. Fixed 6000 inputs with original control tape, one segment per client. Next only qualified widths on ordinary and mirror-10 autonomous 38400 controls, then independently cold long segments. Startup and reset, active time, overlap, CPU, memory, callback, pressure, state and query quality before recommending a width. Preserve technical holds/interruptions.'))
    print('FROZEN',kind,len(ids),policy)
def admission(s,guard,n,extra,log_budget,drive):
    cap=ceiling(guard,s,evidence=drive,saving=log_budget)
    residual=(s['available']-max(guard.commit,math.ceil(.09*s['limit']))-guard.instance*n,
              s['free']-guard.ram-guard.instance*n)
    errors=set(cap['by_slots'][n])
    if min(residual)<extra:errors.add('reserve swing')
    if n>1 and s['cpu']>55:errors.add('host activity')
    return dict(causes=sorted(errors),margin=list(residual),limit=cap['max_safe'])
def decision(d,e,n,extra,frames):
    check=survey(d,e,8,.35);g=Guard();records=[]
    for t in check['readings']:
        z=t['facts'];records.append(admission(z,g,n,extra,needed_disk(frames,960,1,1),e.drive[:1]))
    amounts=[t['facts']['available']for t in check['readings']]
    spread=max(amounts)-min(amounts)
    return dict(survey=check,bound=records,spread=spread,ok=check['ceiling']>=n and spread<=384 and all(not r['causes']for r in records))
def steady(check,observations,windows,consecutive):
    must(2<=consecutive<=windows<=12,'bounded survey count')
    history=[];streak=0;last=None
    for i in range(windows):
        check()
        r=observations()
        facts=[a['facts']for a in r['survey']['readings']]
        pages={f['page_total']for f in facts}
        if last is None:last=facts[0]['page_total']
        page_change=pages!={last}
        # No process exists at this stage. A page-file size change cancels this
        # allocation even if the host later becomes idle.
        streak=streak+1 if r['ok']and not page_change else 0
        history.append(r)
        if page_change or streak>=consecutive:break
    return dict(history=history[:-1],**history[-1],qualified=streak>=consecutive,stable=streak,page_change=page_change)
def precheck(e,d,p,cmd):
    must(time.time()<p['until'],'expired')
    if p['previous']:
        source=e/'核验'/(slug(p['previous']['study'])+'.json')
        must(sha(source)==p['previous']['identity'],'predecessor changed')
    must(sha(e/'基准/design02.json')==p['design'],'study changed')
    for root in [e,d,envroot('SKUL_REGISTER')]:must(not(root/'STOP').exists(),'manual hold')
    must(sha(envroot('SKUL_REGISTER')/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'frozen studies')
    must(not any((p.info['name']or'').casefold()=='skul.exe'for p in psutil.process_iter(['name'])),'existing game')
    must(not(e/'实验'/slug(cmd[0])).exists(),'assigned name already used')
    must(sha(here/'engine_run.py')==p['driver']and sha(here/'resources.py')==p['guard']and
        sha(here/'capacity.py')==p['capacity']and all(sha(here/k)==v for k,v in p['audit'].items()),'condition sources')
    for name,hash0 in p['versions'].items():must(sha(d/'builds'/slug(name)/'bin/SkulGym.dll')==hash0,'library')
    for k,digest in p['lanes'].items():
        folder=d/'instances'/str(int(k))
        must(sha(folder/'prepared.json')==digest and not list((folder/'Skul/BepInEx/plugins').iterdir()),'lane readiness')
    if p['phase']=='fixed':must(p['input_sha'][cmd[0]]==sha(e/'实验/tree01/slot01/actions.bin'),'action source')
def releasing(phase,n,warning,issue,parts,reference):
    if warning:return 'reserve'
    if issue:return 'quality'
    if phase=='fixed':
        must(len(parts)==n,'missing comparison')
        if reference is None:
            must(n==1,'no reference')
        elif not all(equal(reference,v)['aligned']for v in parts):return 'replay'
    return 'admit'
def launch(label):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');work=e/'work';spec=work/(slug(label)+'.json');s=read(spec)
    directory=work/(label+'-decisions');directory.mkdir()
    released=set();held=set();pressure=False;done=0;reference=None
    for i,cmd in enumerate(s['jobs']):
        key=cmd[0];case,frames,n=s['allocation'][i]
        must(cmd==job(key,case,frames,n,next(iter(s['versions'])),s['phase']),'assignment')
        precheck(e,d,s,cmd)
        start=time.perf_counter()
        inspect=lambda:decision(d,e,n,s['supplement'],frames)
        trigger='ok'
        if s['phase']=='fixed'and n>1 and n-1 not in released:trigger='previous width incomplete'
        if n in held:trigger='matching allocation held'
        if pressure and n>1:trigger='prior pressure'
        if trigger=='ok':
            capacity=steady(lambda:precheck(e,d,s,cmd),inspect,s['window_count'],s['stable_count'])
            if capacity['page_change']:trigger='page file changed';pressure=True
            elif not capacity['qualified']:trigger='insufficient stable headroom'
        else:capacity=dict(inspect(),history=[],qualified=False,stable=0,page_change=False)
        approval=dict(source=sha(spec),name=key,when=stamp(),readings=capacity,eligibility=trigger,
            seconds_waiting=time.perf_counter()-start)
        if trigger!='ok':
            held.add(n);save(directory/(key+'.json'),approval);print('HOLD',key,trigger,flush=True)
            if n==1:held.update(range(1,5))
            continue
        precheck(e,d,s,cmd)
        sub=slug(key+'_batch');file=work/(sub+'.json')
        unit=dict(s,jobs=[cmd],owner=sha(spec),selected=i)
        save(file,unit)
        approval.update(batch=sub,protocol=sha(file));save(directory/(key+'.json'),approval)
        print('START',i,key,stamp(),flush=True)
        cpu=time.perf_counter()
        child=subprocess.run([sys.executable,'-B','-u',str(here/'suite.py'),sub],cwd=here,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        (directory/(key+'.out')).write_bytes(child.stdout+child.stderr)
        receipt=work/(sub+'-receipts')/(key+'.json')
        if child.returncode or not receipt.exists()or read(receipt)['exit']:
            print('INCOMPLETE',key,(child.stdout+child.stderr)[-480:].decode(errors='replace'),flush=True)
            raise RuntimeError('retained unsuccessful run')
        root=e/'实验'/key
        control=read(root/'safety.json');must(control['no_clients']and not control['faults']and control['save_unchanged']and control['original_binaries_unchanged'],'protection')
        rate=read(root/'timing.json')
        records=[json.loads(v)for v in (root/'resources.jsonl').read_bytes().splitlines()]
        warned=any(v['pressure']or v.get('early')for v in records)
        evidence,parts=review_one(root,s,n)
        verdict=releasing(s['phase'],n,warned,evidence['flagged'],parts,reference)
        if verdict=='admit':
            released.add(n)
            if reference is None and parts:reference=parts[0]
        else:
            if warned:pressure=True
            held.update(range(n,5))
            print('HOLD HIGHER',key,verdict,flush=True)
        save(directory/(key+'.review.json'),dict(admission=sha(directory/(key+'.json')),receipt=sha(receipt),verdict=verdict,
            state=sha(root/'safety.json'),reasons=evidence['issues']))
        done+=1
        print('PASS',i,key,rate['frames'],round(rate['rate'],1),round(time.perf_counter()-cpu,2),warned,flush=True)
    print('PASS COMPLETE',label,done,'planned',len(s['jobs']),stamp(),flush=True)
def equal(a,b):
    fields={}
    for k in ('commands','state','rng','steps','suggested'):
        if len(a[k])!=len(b[k]):return dict(aligned=False,n=min(len(a[k]),len(b[k])),reason='end')
        v=np.flatnonzero(np.any(a[k]!=b[k],axis=1))
        if len(v):fields[k]=dict(count=len(v),first=int(v[0]))
    return dict(aligned=not fields,issues=fields,n=len(a['state']))
def review_one(root,s,n):
    manifest=read(root/'manifest.json');opts=manifest['options'];z,_=service(root)
    safe=read(root/'safety.json')
    must(safe['resources']==sha(root/'resources.jsonl')and safe['no_clients']and safe['save_unchanged']and
         safe['original_binaries_unchanged']and not safe['faults']and safe['admissions']==n,'verified session')
    design=envroot('SKUL_EVIDENCE')/'基准/design02.json'
    must(sha(design)==s['design']and manifest['case']==read(design)['cases'][opts['case']],'actual initial settings')
    choice=s['allocation'][next(i for i,j in enumerate(s['jobs'])if j[0]==root.name)]
    must(choice==[opts['case'],opts['frames'],n]and opts['batch']==960 and
         opts['mode']==('full'if s['phase']=='fixed'else'auto'),'assignment')
    must(opts['threads']==1 and opts['extra']==s['settings']and opts['slots']==n and opts['repeats']==1 and
         z['programs']==[s['versions'][opts['build']]]*n and z['controlled_inputs']==z['callback_count'],'execution')
    raw=[];rows=[];faults=Counter();issues=Counter();peak=0.;usable=0
    if z['resources']['pressure']:issues['reserve']+=z['resources']['pressure']
    for k in range(1,n+1):
        h=root/('slot%02d'%k);t=Trace(h);readback=delivery(t);note=lane(h,1,False);ledger=None
        if any(count for item,count in readback.items()if not item.startswith('raw_')):issues['keys']+=1
        if opts['mode']=='full':
            f=root.parent/'tree01/slot01/actions.bin';tapetest(t,f)
            must(s['input_sha'][root.name]==sha(f),'unchanged tape')
            if t.num!=opts['frames']:issues['early_end']+=1
            raw.append(describe(t))
        else:
            a=prepare(h)
            if (any(a['issues'].values())or any(a['alignment'].values())or not a['terminal_connected']or
                t.facts()['checks']['proposed_diff']):issues['alignment']+=1
            usable+=a['live']['fighting']['n'];ledger=a['ledger']
        billed=price(t)
        if billed['appraisal']['invalid']:issues['price']+=1
        if (note['metrics']['type_fault']or note['metrics']['stalled']or
            (manifest['case']['type']=='castle'and not note['attributed'])):issues['progress']+=1
        if t.num!=opts['frames']and t.end['terminal']=='budget':issues['coverage']+=1
        faults.update(note['types'])
        rows.append(dict(slot=k,frames=t.num,terminal=t.end['terminal'],chapter=t.latest['chapter'],room=t.latest['room'],
            readback=readback,log=note['version'],meter=sha(h/'meter-000.f64'),ledger=ledger,
            actions=sha(t.recording/'actions.bin'),journal=billed['journal'],valuation=billed['appraisal']))
    if any(v for k,v in z['sentinels'].items()if k.endswith('faults')):issues['query']+=1
    ress=z['resources'];peak=max(ress['peak_private'].values())
    return dict(tag=root.name,case=opts['case'],n=n,inputs=z['controlled_inputs'],physics=z['fixed_steps'],programs=z['programs'],
          active=z['wall_active'],inclusive=z['wall_inclusive'],usable=usable,control_hz=z['effective_active_hz'],inclusive_hz=z['inclusive_hz'],
          combat_hz=usable/z['wall_active'],combat_inclusive=usable/z['wall_inclusive'],real_progress=z['logic_speed'],
          cpu=z['active_cpu_10k'],overlap=z['overlap_fraction'],p95=z['pacing_us']['p95'],p99=z['pacing_us']['p99'],
          peak=peak,live_peak=ress['sum_private_peak_observed'],boot=z['boot_s'],reset=z['reset_s'],mean=z['pacing_us']['mean'],stats=ress,sentinel=z['sentinels'],footprint=z['footprint'],
          terminals=z['terminals'],issues=issues,flagged=bool(issues),events=faults,rows=rows),raw
def aggregate(values):
    combined=defaultdict(lambda:defaultdict(list))
    for x in values:combined[x['case']][x['n']].append(x)
    results={}
    for case,by_width in combined.items():
        avg={}
        for n,rows in by_width.items():
            item=avg[n]=dict(runs=len(rows),clients=len(rows)*n,inputs=sum(x['inputs']for x in rows),problems=sum(x['flagged']for x in rows),
                  peak=max(x['peak']for x in rows),live_peak=max(x['live_peak']for x in rows),
                  min_commit=min(x['stats']['minimum']['available']for x in rows),min_ram=min(x['stats']['minimum']['free']for x in rows))
            for k in ('control_hz','inclusive_hz','combat_hz','combat_inclusive','real_progress','cpu','overlap','mean','p95','p99'):
                a=[x[k]for x in rows];item[k]=geometric_mean(a)if min(a)>0 else 0.
        for n,item in avg.items():
            item['gain']=item['control_hz']/avg[1]['control_hz']if 1 in avg else None
            item['efficiency']=item['gain']/n if item['gain']else None
            item['combat_gain']=item['combat_hz']/avg[1]['combat_hz']if avg.get(1,{}).get('combat_hz')else None
        results[case]=avg
    return results
def review(tag,out):
    e=envroot('SKUL_EVIDENCE');w=e/'work';p=w/(slug(tag)+'.json');s=read(p);folder=w/(tag+'-decisions')
    must(all(sha(here/k)==v for k,v in s['audit'].items()),'analysis drift')
    pool=[];pairs=[];values=[];blocked=[]
    for i,cmd in enumerate(s['jobs']):
        label=cmd[0];r=read(folder/(label+'.json'));must(r['source']==sha(p),'admission decision')
        if r['eligibility']!='ok':
            blocked.append(dict(tag=label,reason=r['eligibility'],n=s['allocation'][i][2],margin=[z['margin']for z in r['readings']['bound']]))
            continue
        sub=w/(r['batch']+'.json');rec=read(w/(r['batch']+'-receipts')/(label+'.json'));h=e/'实验'/label
        must(sha(sub)==r['protocol']and read(sub)['jobs']==[cmd]and rec['exit']==0 and all(sha(h/k)==v for k,v in rec['hashes'].items()),'closed receipt')
        item,raw=review_one(h,s,s['allocation'][i][2])
        when=read(folder/(label+'.review.json'))
        must(when['admission']==sha(folder/(label+'.json'))and when['receipt']==sha(w/(r['batch']+'-receipts')/(label+'.json'))and
             when['state']==sha(h/'safety.json')and when['reasons']==item['issues'],'early review evidence')
        if when['verdict']!='admit':item['flagged']=True
        cap=r['readings']
        must(cap['qualified']and cap['stable']==s['stable_count']and not cap['page_change']and
             all(x['ok']for x in (cap['history']+[cap])[-s['stable_count']:]),'stable windows')
        item.update(launcher_s=rec['wall'],admission=when['admission'],verdict=when['verdict'],
                 waited=r['seconds_waiting'],intake_windows=len(cap['history'])+1,
                 dispatch_hz=item['inputs']/(r['seconds_waiting']+rec['wall']),
                 dispatch_combat=item['usable']/(r['seconds_waiting']+rec['wall']))
        values.append(item)
        pool.extend(((label,k+1,x)for k,x in enumerate(raw)))
    if s['phase']=='fixed':
        for a,b in combinations(pool,2):
            row=equal(a[2],b[2]);pairs.append(dict(a=[a[0],a[1]],b=[b[0],b[1]],**row))
    avg=aggregate(values);levels=sorted(set(m[2]for m in s['allocation']));allowed=0
    for n in levels:
        if all(avg.get(case,{}).get(n,{}).get('runs')==2 and not avg[case][n]['problems']for case in {c[0]for c in s['allocation']}):
            if s['phase']=='fixed'and any(not x['aligned']and max(int(x['a'][0].rsplit('w',1)[1]),int(x['b'][0].rsplit('w',1)[1]))<=n for x in pairs):break
            allowed=n
        else:break
    next_width=1
    if s['phase']=='auto'and allowed:
        # Equal weight to ordinary and mirror starts. Cost includes process boundaries.
        next_width=max(range(1,allowed+1),key=lambda n:geometric_mean(v[n]['combat_inclusive']for v in avg.values())if min(v[n]['combat_inclusive']for v in avg.values())>0 else 0.)
    result=dict(code=sha(Path(__file__)),protocol=sha(p),program=next(iter(s['versions'].values())),phase=s['phase'],allowed=allowed,
       next_width=next_width,blocked=blocked,reports=values,statistics=avg,pairs=pairs,
       scope='Combined rates use common wall time from first active to last reply. Geometric mean of two cohorts per width except when held. Nonidentical action opportunities, earlier stops and startup skew are kept. No success or universal speed claim.')
    save(e/'核验'/(slug(out)+'.json'),result)
    print('CHECKED',len(values),'holds',len(blocked),'aligned',sum(q['aligned']for q in pairs),'of',len(pairs),'allowed',allowed,'next',next_width)
    for c,states in avg.items():print(c,[(n,round(v['control_hz'],1),round(v['combat_hz'],1),round(v['live_peak']),v['min_commit'])for n,v in sorted(states.items())])
if __name__=='__main__':
    a=sys.argv
    if a[1]=='launch':launch(a[2])
    else:review(*a[1:3])
