"""Resume only unplayed, independent cold starts. Choose a safe width at each boundary.
Reuses the same finite dispatcher and controller; no scheduled worker or persistent service.
Never fall back after a controlled input. Keep admission failures in the ordinary cost ledger.
"""
from engine_run import *
from capacity import survey,needed_disk
from parallel_diagnostic import proof
from reconcile import receipt
from isolated_intervals import one,summarize
from collections import defaultdict
import suite

def margins(values,config,lanes=2):
    base=max(config['commit'],math.ceil(.09*values['limit']))
    hold=lanes*config['instance']
    return dict(commit=values['available']-base-hold,physical=values['free']-config['ram']-hold)
def selection(sample,limits,reserve):
    rows=[margins(r['facts'],limits)for r in sample['readings']]
    must(rows and reserve>=0,'capacity sample')
    safe=sample['ceiling']
    room=min(min(s['commit'],s['physical'])for s in rows)
    if safe<=0:return 0
    if safe>=2 and room>=reserve and max(r['facts']['cpu']for r in sample['readings'])<55:return 2
    return 1

def prefix(e,original,position):
    src=e/'work'/(slug(original)+'.json');p=read(src)
    must(0<=position<len(p['jobs'])and all(cmd[cmd.index('--slots')+1]=='2'and cmd[cmd.index('--repeats')+1]=='1'for cmd in p['jobs']),'two independent clients')
    processed=[]
    for idx,row in enumerate(p['jobs']):
        label=row[0];f=e/'实验'/label
        if idx<position:
            v=receipt(e,original,label)
            must(v['exit']==0 and 'timing.json'in v['hashes'],'partial prefix')
            processed.append(dict(study=original,command=row,batch=idx))
        elif idx==position:
            v=receipt(e,original,label);s=read(f/'safety.json')
            must(v['exit']!=0 and s['admissions']==0 and not any(f.glob('slot*'))and not(f/'timing.json').exists(),'original launch has controls')
            must(s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged']and not s['faults']and
                 read(f/'preflight.json')['denied']==['commit'],'no other failure')
        else:must(not f.exists(),'already dispatched')
    return p,processed

def plan(original,key,pos,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    must(time.time()<until<=time.time()+86400 and not(e/'work'/(slug(key)+'.json')).exists(),'finite window')
    initial,kept=prefix(e,original,pos)
    for k,v in initial['audit'].items():must(sha(here/k)==v,'underlying program changed')
    must(sha(here/'engine_run.py')==initial['driver']and sha(here/'resources.py')==initial['guard']and
         sha(here/'capacity.py')==initial['capacity'],'no reductions')
    current=dataclasses.asdict(Guard());seen=[]
    history=['scale_live25_00p2','scale_live25_01p2','steady_pair25_run0']+[q['command'][0]for q in kept]
    for tag in history:
        f=e/'实验'/slug(tag);measured=proof(f);pre=read(f/'preflight.json')
        must(pre['guard']==current and pre['slots_requested']==2 and measured['admitted']==2,'comparable memory settings')
        start=margins(pre['facts'],current)['commit']
        seen.append(dict(label=tag,loss=start-measured['minimum_excess_with_reservations'],
               reserve_warnings=measured['forecast_pressure'],source=sha(f/'resources.jsonl')))
    # Account for all previous dips, including ones during an earlier reservation shortage.
    reserve=math.ceil(max(0.,max(v['loss']for v in seen))/128)*128
    job=initial['jobs'][pos]
    config={k:initial[k]for k in ['driver','guard','capacity','versions','design','audit']}
    config['audit']=dict(config['audit'],**{k:sha(here/k)for k in ['rotation_capacity.py','suite.py','reconcile.py','early_warning.py','envelope.py']})
    remain=len(initial['jobs'])-pos
    estimate=remain*2*needed_disk(int(job[job.index('--frames')+1]),960,1,1)
    must(shutil.disk_usage(e).free//2**20>=current['data_disk']+estimate,'space')
    save(e/'work'/(key+'.json'),dict(**config,original=original,source=sha(e/'work'/(original+'.json')),reserved=reserve,history=seen,
        remaining=remain,original_refusal=sha(e/'实验'/job[0]/'safety.json'),preserved=kept,issued=stamp(),until=until,position=pos,
        objective='Preserve 48 independent starts. Due to an observed capacity loss, use paired or serial dispatch with documented additional margin for two. Only clock and release allowlists previously registered. Count admission and gaps, never claim an uninterrupted two-process run.'))
    print('FROZEN',key,remain,'two-client assignments, supplemental margin',reserve)
def config(e,key):
    f=e/'work'/(slug(key)+'.json');s=read(f)
    must(sha(e/'work'/(s['original']+'.json'))==s['source']and all(sha(here/k)==h for k,h in s['audit'].items()),'source drift')
    root=read(e/'work'/(s['original']+'.json'))
    must(sha(e/'实验'/root['jobs'][s['position']][0]/'safety.json')==s['original_refusal'],'missing refusal')
    must(root['jobs'][:s['position']]==[r['command']for r in s['preserved']],'previous assignments')
    for k,v in s['versions'].items():must(sha(envroot('SKUL_LAB')/'builds'/k/'bin/SkulGym.dll')==v,'executable changed')
    return f,s,root

def childrow(original,key,index,count,seq):
    job=list(original);job[0]=slug(f'{key}_{index:02d}_{seq}p{count}')
    job[job.index('--slots')+1]=str(count)
    return job

def dispatch(key):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');f,s,root=config(e,key)
    pages=e/'work'/(key+'-account')
    if not pages.exists():
        pages.mkdir();save(pages/'protocol.json',dict(protocol=sha(f),created=stamp()))
    must(read(pages/'protocol.json')['protocol']==sha(f),'wrong window')
    for index in range(s['position'],len(root['jobs'])):
        pending=2;seq=0
        while pending:
            marker=pages/f'{index:02d}_{seq}.json'
            if marker.is_file():
                note=read(marker);v=receipt(e,note['study'],note['command'][0])
                must(v['exit']==0 and note['command']==childrow(root['jobs'][index],key,index,note['count'],seq),'resume identity')
                pending-=note['count'];seq+=1;continue
            must(not any((e/'实验'/childrow(root['jobs'][index],key,index,k,seq)[0]).exists()for k in [1,2]),'unresolved attempt')
            if any((w/'STOP').exists()for w in (d,e,envroot('SKUL_REGISTER')))or time.time()>s['until']:
                print('HOLD',index,seq,'end or stop');return
            must(not any((v.info['name']or'').lower()=='skul.exe'for v in psutil.process_iter(['name'])),'another game')
            before=survey(d,e,samples=8,delay=.4)
            count=min(pending,selection(before,dataclasses.asdict(Guard()),s['reserved']))
            if count==0:
                save(pages/('held_'+uuid.uuid4().hex+'.json'),dict(sample=before,at=stamp(),index=index,seq=seq))
                print('HOLD',index,seq,'insufficient capacity; no process requested');return
            job=childrow(root['jobs'][index],key,index,count,seq)
            tag=slug(job[0]+'_batch');leaf=e/'work'/(tag+'.json')
            save(leaf,dict(**{k:s[k]for k in ['until','driver','guard','capacity','design','versions']},jobs=[job],issued=stamp(),
               parent=sha(f),observation=before,purpose=s['objective']))
            print('ACCEPT',index,seq,count,job[0],flush=True)
            suite.run(tag)
            v=receipt(e,tag,job[0]);must(v['exit']==0 and 'timing.json'in v['hashes'],'incomplete client attempt')
            save(marker,dict(command=job,count=count,study=tag,finished=stamp(),allocation=sha(leaf),batch=index))
            pending-=count;seq+=1
    print('PASS COMPLETE',key,s['remaining']*2,'new client slots',stamp())
def review(key,out):
    e=envroot('SKUL_EVIDENCE');f,s,root=config(e,key);pages=e/'work'/(key+'-account')
    groups=defaultdict(list);records=list(s['preserved'])
    for index in range(s['position'],len(root['jobs'])):
        pending=2;seq=0
        while pending:
            x=read(pages/f'{index:02d}_{seq}.json')
            count=x['count'];study=x['study'];pr=e/'work'/(study+'.json')
            must(1<=count<=pending and x['command']==childrow(root['jobs'][index],key,index,count,seq),'signed allocation')
            leaf=read(pr)
            must(sha(pr)==x['allocation']and leaf['parent']==sha(f)and [x['command']]==leaf['jobs'],'version')
            must(min(pending,selection(leaf['observation'],dataclasses.asdict(Guard()),s['reserved']))==count,'headroom')
            pending-=count;seq+=1;records.append(x)
    for record in records:
        job=record['command'];t=record['study']
        r=receipt(e,t,job[0]);must(r['exit']==0,'not completed')
        row=one(e,s,r,job);row.update(assignment=record['batch'],receipt=t)
        groups[row['clients']].append(row)
        print(row['label'],row['inputs'],row['terminals'],len(row['issues']),flush=True)
    rows=sorted([r for q in groups.values()for r in q],key=lambda r:r['utc_end'])
    stats=summarize(rows)
    must(stats['results']['clients']==2*len(root['jobs']),'coverage')
    folder=e/'核验'/slug(out);folder.mkdir()
    save(folder/'rotations.json',dict(program=sha(Path(__file__)),source=sha(f),series=rows,total=stats,by_width={k:summarize(q)for k,q in groups.items()},
        reserved_extra=s['reserved'],interrupted=s['original_refusal'],precheck_holds=len(list(pages.glob('held_*.json'))),
        note='Per-width rates exclude waiting for capacity and are not a controlled speed comparison. Lifecycle cost is measured by the launcher. Original interruption and calendar time must also be reported.'))
    print('CHECKED',stats['results'],stats['terminals'],len(stats['unqualified']))
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],sys.argv[3],int(sys.argv[4]),float(sys.argv[5]))
    elif sys.argv[1]=='run':dispatch(sys.argv[2])
    else:review(*sys.argv[1:3])
