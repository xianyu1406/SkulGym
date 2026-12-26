"""Scene-read autonomous clients. The short benchmark is not a long-session certificate."""
from engine_run import *
from real_capacity import Pool,layout,cpus,allowance
from actor_groups import lane,idle,placement,EXTRA
from actor_review import inspect_updates,load_actor
from actor_query_trial import inspect as queries
from query_scale import references
from capacity import survey
from staggered_boot import TitleGate,replay_window
from evidence import readrows
from long_resource import aggregate,feasible,decision
from engine_bench import solution
from intake_alignment import verify
from room_memory import budget as monitor
import csv,statistics,numpy as np

WORK=240000
CASES=('castle','mirror')
def binding():
    files=('long_cohort.py','long_resource.py','room_memory.py','cohort_contract.py','actor_groups.py','query_scale.py',
        'engine_run.py','actor_review.py','actor_study.py','actor_query.py','actor_query_trial.py','real_capacity.py',
        'resources.py','capacity.py','early_warning.py','staggered_boot.py','intake_alignment.py','engine_bench.py')
    return {x:sha(here/x)for x in files}
def source():
    e=envroot('SKUL_EVIDENCE')
    x=references()
    start=e/'核验/qs3_27_order.json'
    s=read(start)
    must(s['qualified']and s['width']==3 and s['version']['program']==x['program'] and
       s['version']['player']==x['player'],'repeated short work')
    intro=e/'核验/actor_route26b_result.json';v=read(intro)
    must(v['scope']=='route'and len(v['rows'])==2 and v['player']==x['player']and v['accepted']and
         all(z['target']==WORK and z['workers']==1 for z in v['rows']),'validated reference task')
    return dict(**x,script=binding(),small=sha(start),long_raw=sha(intro))
def prior(q):
    e=envroot('SKUL_EVIDENCE');rows=[]
    must(len(q['previous'])==q['width']-1,'previous counts')
    for i,m in enumerate(q['previous'],1):
        f=e/'核验'/(slug(m['tag'])+'_rooms.json');a=read(f)
        must(sha(f)==m['sha']and a['sources']==q['sources']and a['case']==q['case']and
             a['width']==i and a['qualified']and a['advance']and
             a['enrollment']==sha(e/'work'/(m['tag']+'.json')),'long context')
        rows.append(a)
    return rows
def envelope(q):
    track=prior(q);high=feasible(track,q['width'])
    return Guard()if high is None or 64*math.ceil((1.2*high+128)/64)>=Guard().instance else solution(high)
def enroll(tag,case,until,earlier):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');n=len(earlier)+1
    must(1<=n<=6 and len(set(earlier))==len(earlier)and case in CASES and time.time()<until<=time.time()+86400,'scope')
    q=dict(tag=slug(tag),issued=stamp(),until=until,sources=source(),topology=layout(),design=sha(e/'基准/design02.json'),
        previous=[dict(tag=slug(k),sha=sha(e/'核验'/(slug(k)+'_rooms.json')))for k in earlier],
        installation=sha(e/'基准/installation.json'),case=case,width=n,work=WORK,margin=EXTRA,
        replicas={str(j):sha(d/'instances'/str(j)/'prepared.json')for j in range(1,n+1)},
        initial=read(e/'基准/design02.json')['cases'][case],
        purpose='Throughput of all autonomous controls, displayed combat exposure and actual progress. No synthetic resets. Every death retained. Not a same-input speed measurement, win-rate or training. A separate guard is required for longer episodes.')
    q['budget']=dataclasses.asdict(envelope(q))
    q['unit']=dict(label=slug(tag+'_clients'),work=WORK,case=case,**placement(n))
    for j in range(1,n+1):cpus(q['topology'],q['unit']['placement'],j)
    save(e/'work'/(tag+'.json'),q)
    print('ENROLLED',tag,case,n,q['budget']['instance'])
def link(tag):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');p=e/'work'/(slug(tag)+'.json')
    q=read(p);r=q['unit'];n=q['width'];g=envelope(q)
    must(q['tag']==tag and q['sources']==source()and q['budget']==dataclasses.asdict(g)and layout()==q['topology']and
        q['margin']==EXTRA and q['case']in CASES and r==dict(label=tag+'_clients',case=q['case'],work=WORK,**placement(n))
        and q['initial']==read(e/'基准/design02.json')['cases'][q['case']]and q['design']==sha(e/'基准/design02.json')and
        q['installation']==sha(e/'基准/installation.json'),'source drift')
    return d,e,p,q,r,g,e/'work'/(tag+'-receipts')
def preflight(d,e,p,q,r,g,book):
    reports=[];base=None;streak=0;disk=needed_disk(WORK,360,1,1)
    for _ in range(6):
        idle(d,e,q,r)
        facts=[v['facts']for v in survey(d,e,8,.35,g)['readings']]
        if base is None:base=facts[0]['page_total']
        checks=[allowance(g,v,[],q['width'],EXTRA,disk,e.drive[0])for v in facts]
        lower=min(v['available']for v in facts);higher=max(v['available']for v in facts)
        clear=higher-lower<=384 and all(x['page_total']==base for x in facts) and not any(c['causes']for c in checks)
        streak=streak+1 if clear else 0
        reports.append(dict(readings=facts,checks=checks,accepted=clear))
        if streak==2 or any(v['page_total']!=base for v in facts)or any('additional margin'in z['causes']for z in checks):break
    return dict(at=stamp(),study=sha(p),windows=reports,admitted=streak==2,page=base,disk=disk)
def child(tag):
    d,e,p,q,r,g,book=link(tag);idle(d,e,q,r)
    f=book/'start.json';entry=read(f);n=r['width']
    must(entry['admitted']and entry['study']==sha(p)and entry['disk']==needed_disk(WORK,360,1,1),'admission')
    opt=argparse.Namespace(label=r['label'],case=r['case'],mode='auto',frames=WORK,threads=1,batch=360,slots=n,repeats=1,
        build=q['sources']['role'],extra={'LAB_ACTOR_RECEIPT':'1','LAB_CALLBACKS':'1','LAB_QUERY':'guarded'},
        tape=None,timeout=4000,emit=False,panel=None,envelope=None)
    validate_options(opt)
    h=Pool(r['label'],n,g);h.until=q['until'];h.extra=EXTRA;h.disk_forecast=entry['disk']
    h.launching=TitleGate(h,r['depth'],r['gap'])
    save(h.out/'manifest.json',dict(study=sha(p),program=q['sources']['program'],intake=sha(f),options=vars(opt),driver=sha(Path(__file__))))
    try:
        h.open();must(h.base_page==entry['page'],'page change')
        t=time.perf_counter();sync=threading.Barrier(n)
        with concurrent.futures.ThreadPoolExecutor(max_workers=n)as jobs:
            results=[jobs.submit(lane,h,opt,sync,i,q,{**r,'initial':q['initial']})for i in range(1,n+1)]
            members=[v.result()for v in results]
        wall=time.perf_counter()-t
        save(h.out/'launch-window.json',dict(depth=r['depth'],gap=r['gap'],entries=h.launching.history,code=sha(here/'staggered_boot.py')))
        save(h.out/'timing.json',dict(members=members,wall=wall,at=stamp()))
    finally:h.close()
    must(not h.halted.is_set(),'safety')
def start(tag):
    ctx=link(tag);d,e,p,q,r,g,book=ctx;idle(d,e,q,r)
    book.mkdir();entry=preflight(*ctx);save(book/'start.json',entry)
    if not entry['admitted']:print('HELD',tag,entry['windows'][-1]['checks'][-1]);return
    print('START',0,r['label'],stamp(),flush=True);t=time.perf_counter()
    with (book/'controller.out').open('xb')as out:
        v=subprocess.run([sys.executable,'-B','-u',str(Path(__file__)),'child',tag],cwd=here,
           creationflags=subprocess.CREATE_NO_WINDOW,stdout=out,stderr=out)
    elapsed=time.perf_counter()-t
    h=e/'实验'/r['label']
    save(book/'exit.json',dict(code=v.returncode,at=stamp(),study=sha(p),dispatch=elapsed,controller=sha(book/'controller.out'),
      sources={k:sha(h/k)for k in ('safety.json','timing.json','preflight.json','manifest.json','launch-window.json')if(h/k).exists()}))
    if v.returncode:print('INCOMPLETE',tag,(book/'controller.out').read_text('utf8',errors='replace')[-395:]);return
    print('PASS COMPLETE',tag,stamp())

def check_lane(directory,item,q,r,g,record,offset,fake,reference):
    i=item['slot'];slot=directory/('slot%02d'%i)
    admission=read(slot/'admission.json');pos=read(slot/'placement.json');end=read(slot/'exit.json')
    must(admission['slot']==i and pos['mode']==r['placement']and sorted(pos['actual'])==cpus(q['topology'],r['placement'],i),'placement')
    verify(admission['paired'],g,lambda x,others:Pool.condition(fake,x,others))
    must(admission['paired']['legacy']==Pool.condition(fake,admission['sample'],admission['peers']) and
          admission['dll']==q['sources']['program']and read(slot/'actor-config.json')==reference,'roles')
    must(not end['forced']and not end['code']and not end['error']and end['exited']and end['profile_same']and end['removed'],'close')
    output=read(slot/'e000/latest.json');initial=read(slot/'e000/entry.json')
    n=record['frames'];base=q['initial']['request']
    must(record==read(slot/'e000/result.json')and 0<n<=WORK and output['frame']==n and
         all(output[k]==v for k,v in record['endpoint'].items())and initial['frame']==0 and
         all(initial[k]==output[k]==base[k]for k in ('difficulty','traits','seed')),'actual frames and profile')
    with (slot/'callbacks-000.tsv').open(encoding='utf-8-sig')as stream:
        cb,=list(csv.DictReader(stream,delimiter='\t'))
    must(int(cb['callbacks'])==int(cb['frames'])==n and all(int(cb[v])==0 for v in ('missingOrMultiple','late','extra'))
        and int(cb['maxGap'])<=1 and int(cb['firstFailure'])==-1 and (slot/'actor.stop').read_text('utf-8-sig')==str(n)+' 0','callbacks')
    series,hz,workers,labels=load_actor(slot)
    keys=np.fromfile(slot/'actions.bin',dtype='<i4')
    must(len(keys)==n and workers==1 and np.all(series['unityAfter']==series['unity']+1),'steps')
    facts=inspect_updates(series,hz,keys)
    proper=(series['held']==keys)&(series['sampled']==(1<<18)-1)&(series['bind']==series['unity'])
    exposure=proper&(series['scale']>0)&(series['blocked']==0)&(series['dialogue']==0)&(series['interacting']==0)
    combat=exposure&(series['enemyCount']>0)
    must(facts['verified']==bool(np.all(proper))and np.all(series['predictions1']>=series['predictions0']),'control check')
    count=0;last=-1
    import gzip
    with gzip.open(slot/'states.jsonl.gz','rb')as f:
        for line in f:
            v=json.loads(line);idx=v['frame'];count+=1
            must(last<idx<n and not v.get('sensorError')and v['seed']==initial['seed']and v['difficulty']==base['difficulty']
                and v['traits']==base['traits']and v['room']==series['room'][idx]and abs(v['hp']-series['hp'][idx])<.001,'state')
            last=idx
    must(count>0,'observations')
    query=queries(slot,'guarded',True);heap=series['heap'];usable=heap>=0
    must(int(usable.sum())==int(math.ceil(n/120)),'heap sampling')
    return dict(slot=i,meter=sha(slot/'actor.f64'),readings=sha(slot/'states.jsonl.gz'),actions=sha(slot/'actions.bin'),queries=query,
        admission=len(admission['peers']),n=n,cause=record['terminal'],budget=WORK,elapsed=record['wall'],
        start=record['monotone_begin']-offset,end=record['monotone_end']-offset,cpu=record['process_cpu'],p99=facts['p99_us'],
        mean=facts['mean_us'],p95=facts['p95_us'],max_heap=float(np.max(heap)/2**20),heap_observations=int(usable.sum()),sampled=count,
        controls_in_combat=int(combat.sum()),confirmed_in_combat=int(exposure.sum()),not_confirmed=int(n-proper.sum()),
        unconfirmed_live=int(np.count_nonzero(~proper & (series['scale']>0) & (series['blocked']==0))),
        decided=int(np.sum(series['predictions1']>series['predictions0'])),steps=facts['fixed_steps'],
        room=output['room'],chapter=output['chapter'],damage=output['damage'],taken=output['taken'],health=output['hp'],bosses=output['bossKills'],
        open_static=facts['unblocked_static_with_input']['over_one_second'],monitor=facts['instrumented_us'])
def review(tag):
    d,e,p,q,r,g,book=link(tag);n=r['width'];h=e/'实验'/r['label']
    entry=read(book/'start.json');exit=read(book/'exit.json')
    pre=read(h/'preflight.json');safe=read(h/'safety.json');metadata=read(h/'manifest.json')
    must(sha(p)==entry['study']==exit['study']==metadata['study']and entry['admitted']and exit['code']==0 and
        metadata['intake']==sha(book/'start.json')and exit['controller']==sha(book/'controller.out')and len(exit['sources'])==5 and
        all(sha(h/k)==v for k,v in exit['sources'].items()),'protocol')
    must(pre['guard']==q['budget']and pre['slots_requested']==n and not pre['denied']and
        pre['facts']['page_total']==entry['page']and len(entry['windows'])>=2,'floor')
    for win in entry['windows'][-2:]:
        facts=win['readings'];level=[v['available']for v in facts]
        tests=[allowance(g,t,[],n,EXTRA,entry['disk'],e.drive[0])for t in facts]
        must(len(facts)==8 and max(level)-min(level)<=384 and tests==win['checks']and all(v['page_total']==entry['page']for v in facts)
            and not any(t['causes'] for t in tests),'admission')
    must(safe['no_clients']and safe['original_binaries_unchanged']and safe['save_unchanged']and not safe['faults']and
       safe['resources']==sha(h/'resources.jsonl'),'guard')
    checks=replay_window(read(h/'launch-window.json'),n,dict(cap=r['depth'],gap=r['gap'],code=sha(here/'staggered_boot.py')))
    t=read(h/'timing.json');begin=min(u['records'][0]['monotone_begin']for u in t['members'])
    reference=read(e/'实验/lookup_stages27_00/slot01/actor-config.json')
    must(metadata['options']['mode']=='auto'and metadata['options']['tape']is None and
         metadata['options']['extra']['LAB_QUERY']=='guarded'and reference['application']==q['sources']['program'] and
         reference['ablation']=='full'and not reference['current_save'],'full player')
    fake=argparse.Namespace(guard=g,capacity=n,extra=EXTRA,disk_forecast=entry['disk'],e=e,base_page=entry['page'])
    lanes=[check_lane(h,v,q,r,g,v['records'][0],begin,fake,reference)for v in t['members']]
    must(sorted(l['admission']for l in lanes)==list(range(n)),'membership')
    records=list(readrows(h/'resources.jsonl'));counts=[l['n']for l in lanes]
    watcher=monitor(records,counts)
    must(watcher['page_range']==[entry['page']]*2 and watcher['alarms']==0,'pressure')
    summary=aggregate(lanes,watcher,t['wall'],exit['dispatch'],n)
    earlier=prior(q);gate=decision(summary,earlier[-1]['summary']if earlier else None)
    methods=all(z['queries']['correct']for z in lanes)
    if not methods:gate.update(qualified=False,advance=False)
    final=dict(enrollment=sha(p),references=sha(book/'exit.json'),sources=q['sources'],version=sha(Path(__file__)),case=r['case'],width=n,
        wall=t['wall'],dispatch=exit['dispatch'],launch=checks,watch=safe['resources'],sample=watcher,lanes=lanes,queries=methods,summary=summary,
        scope='Different trajectories and durations are retained. No matched speed attribution or win-rate inference. One new cap requires its own evidence.',
        **gate)
    f=e/'核验'/(slug(tag)+'_rooms.json')
    if f.exists():must(read(f)==final,'repeat')
    else:save(f,final)
    print('RESULT',n,gate,summary['controls_hz'],summary['exposed'],summary['peak'],summary['confirmed'],summary['actual'],methods)
    print([(x['n'],x['cause'],x['room'],x['bosses'],x['not_confirmed'],x['max_heap'])for x in lanes])
if __name__=='__main__':
    if sys.argv[1]=='plan':enroll(sys.argv[2],sys.argv[3],float(sys.argv[4]),sys.argv[5:])
    elif sys.argv[1]=='child':child(sys.argv[2])
    elif sys.argv[1]=='check':review(sys.argv[2])
    else:start(sys.argv[1])
