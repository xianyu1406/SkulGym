"""Resource-certified, two-copy fixed input experiment. No automatic retries or extra slots."""
from __future__ import annotations
from engine_run import *
from envelope import checked,description,controlled_sample
from capacity import survey,needed_disk
from resource_pairs import simultaneous
from service_review import service
from types import SimpleNamespace

def plan(label,certificate,recording,until,alternate=True):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    path=e/'核验'/(slug(certificate)+'.envelope.json')
    cert=read(path);job=cert['request']
    src=e/'实验'/slug(recording)/'slot01/actions.bin'
    must(sha(src)==job['tape']and time.time()<until<=time.time()+86400,'duration or resource record')
    must(not any((x.info['name']or'').casefold()=='skul.exe'for x in psutil.process_iter(['name'])),'idle entry required')
    # Retain the general budget whenever it is available to both workers.
    standard=survey(d,e,10,.4)
    q=dict(job,tape=str(src),slots=2,envelope=certificate,emit=False)
    cap=checked(d,e,SimpleNamespace(**q),sample=False)
    specialized=standard['ceiling']<2
    before=survey(d,e,12,.4,cap)if specialized else standard
    info=e/'work'/(slug(label)+'-capacity.json')
    save(info,dict(ordinary=standard,specialized=specialized,selected=before,cert=sha(path),at=stamp()))
    controlled_sample(before)
    order=[(1,'shared'),(2,'shared')]
    if alternate:
        ref=read(e/'核验/sharing-setup.json')
        must(sha(d/'instances/2-distinct/prepared.json')==ref['distinct']and sha(d/'instances/2/prepared.json')==ref['shared'],'asset pair')
        order.extend([(2,'distinct'),(2,'distinct')])
    order.extend([(2,'shared'),(1,'shared')])
    slots=[];forecast=0
    for i,(count,variant) in enumerate(order):
        tag=slug(f'{label}_{i}p{count}')
        flags=dict(job['extra'],LAB_REPLICA=variant)
        cmds=[tag,'--case',job['case'],'--mode','full','--build',job['build'],'--threads','1',
            '--frames',str(job['frames']),'--repeats',str(job['repeats']),'--batch',str(job['batch']),'--slots',str(count),
            '--tape','@runs/'+recording+'/slot01/actions.bin','--extra',json.dumps(flags,separators=(',',':'))]
        if specialized and count>1:cmds+=['--envelope',certificate]
        slots.append(cmds)
        forecast+=needed_disk(job['frames'],job['batch'],job['repeats'],count)
    must(shutil.disk_usage(e).free/2**20>Guard().data_disk+forecast,'evidence volume')
    save(e/'work'/(label+'.json'),dict(issued=stamp(),until=until,capacity_trial=sha(info),cert=sha(path),generator=sha(Path(__file__)),
         driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
         versions={job['build']:cert['dll']},design=cert['registry'],jobs=slots,order=order,
         purpose='Only fixed-tape short proofs previously measured in the exact build. Compare speed, shared backing, private memory and resource floors. Retain aborts.'))
    print('FROZEN',label,'two-client comparison, profile-based envelope',specialized,'starts',len(slots))

def evaluate(key,out):
    e=envroot('SKUL_EVIDENCE');spec=read(e/'work'/(slug(key)+'.json'))
    path=e/'work'/(key+'-capacity.json');must(spec['capacity_trial']==sha(path),'capacity version')
    allocation=read(path);raw={};services={};history={}
    for command,(n,variant)in zip(spec['jobs'],spec['order'],strict=True):
        tag=command[0];p=e/'实验'/tag
        item,records=service(p)
        profile=read(p/'preflight.json')
        must(item['slots']==n and not item['resources']['pressure']and item['resources']['page_start']==item['resources']['page_peak'],'resource audit')
        must(item['callback_count']==item['controlled_inputs'],'callback audit')
        must(item['controlled_inputs']==int(command[command.index('--frames')+1])*int(command[command.index('--repeats')+1])*n,'short replay cannot be partial')
        must(all(info['commands_equal']for info in records),'input consistency')
        if n==2:
            if allocation['specialized']:
                file=e/'核验'/(command[command.index('--envelope')+1]+'.envelope.json')
                must(sha(file)==allocation['cert'] and profile['guard']==load_bounds(file),'registered limits')
            raw[tag]=simultaneous(p/'resources.jsonl')
        services[tag]=item;history[tag]=records
    singles=[q for q in services.values()if q['slots']==1]
    reference={k:statistics.geometric_mean(v[k]for v in singles)for k in ['effective_active_hz','inclusive_hz','logic_speed','active_cpu_10k']}
    rows=[]
    for command,(n,variant)in zip(spec['jobs'],spec['order'],strict=True):
        tag=command[0];v=services[tag]
        baseline=reference
        row=dict(tag=tag,case=v['case'],n=n,backing=variant,rate=v['effective_active_hz'],inclusive=v['inclusive_hz'],logic=v['logic_speed'],
              overlap=v['overlap_fraction'],peak_private_observed=v['resources']['sum_private_peak_observed'],
              minimum=v['resources']['minimum'],speedup=v['effective_active_hz']/baseline['effective_active_hz'],
              efficiency=v['effective_active_hz']/(n*baseline['effective_active_hz']),
              inclusive_speedup=v['inclusive_hz']/baseline['inclusive_hz'],active_cpu_10k=v['active_cpu_10k'],
              host_mean=v['resources']['CPU_host_mean'],cpu_ratio=v['active_cpu_10k']/baseline['active_cpu_10k'],
              initial_divergence_count=v['intake_discrepancies'])
        if n==2 and raw[tag].get('n',0):row['resident_uss_median']=raw[tag]['summary']['unique']['median']
        rows.append(row)
        print(tag,n,variant,round(row['rate'],1),round(row['inclusive'],1),round(row['efficiency'],3),round(row['overlap'],3),row['minimum']['available'])
    root=e/'核验'/slug(out);root.mkdir()
    save(root/'comparison.json',dict(rows=rows,allocation=allocation,program=sha(Path(__file__)),reference=reference))
    save(root/'services.json',services);save(root/'episodes.json',history);save(root/'resident.json',raw)
    print('PASS verified cohort',sum(v['controlled_inputs']for v in services.values()))
def load_bounds(file):
    return read(file)['measure']['bounds']
if __name__=='__main__':
    if sys.argv[1]=='plan':
        plan(*sys.argv[2:5],float(sys.argv[5]),alternate='--same-backing-only'not in sys.argv[6:])
    else:evaluate(*sys.argv[1:3])
