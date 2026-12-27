"""Finite player queue using the existing independent Unity observation build.

The component executes no training or official evaluation. Each ticket owns a
fresh private process. Previously observed work durations never enter scheduling.
"""
import argparse
import concurrent.futures
import dataclasses
import gzip
import hashlib
from pathlib import Path
import subprocess
import sys
import threading
import time

from actor_groups import EXTRA,PlayerClient,idle,placement
from actor_pairs import compare
from actor_review import load_actor
from capacity import needed_disk,survey
from cohort_contract import Segment,combine
from engine_run import Guard,envroot,episode,must,read,save,sha,slug,stamp,validate_options
from evidence import readrows
from long_cohort import WORK,source,check_lane
from real_capacity import Pool,allowance,cpus,layout
from resources import ResourceMeter
from room_memory import budget
from staggered_boot import TitleGate,replay_window

home=Path(__file__).resolve().parent
TRIALS=('mixed_free','mixed_wave','mirror_wave','mirror_free')
def setup(condition):
    must(condition in TRIALS,'phase')
    tiny=condition.startswith('mixed_');w=2 if tiny else 3
    jobs=[('tree',6000),('hero',12000)]*2 if tiny else [('mirror',WORK)]*6
    return placement(w),[dict(ticket=i,case=k,n=n)for i,(k,n)in enumerate(jobs,1)]
def prior_labels(condition,prior):
    index=TRIALS.index(condition)
    must(index==len(prior) and len(prior)==len(set(prior)),'previous batch count')
    return list(zip(TRIALS[:index],prior))

def parameters(tag,condition,prior):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');slug(tag)
    r,work=setup(condition);n=r['width'];r.update(label=slug(tag+'_clients'))
    role=source();definitions=read(e/'基准/design02.json')['cases']
    reviewed={}
    for key in ('qs5_27_order','rl_mirror27w3_rooms','vacancy27_vacancy'):
        f=e/'核验'/(key+'.json');data=read(f)
        if key=='qs5_27_order':must(data['qualified']and data['version']['program']==role['program'],'short groups')
        if key=='rl_mirror27w3_rooms':
            must(data['qualified']and data['width']==3 and data['sources']==role and
                 data['summary']['all_confirmed']and not data['summary']['pressure'],'long group')
        reviewed[key]=sha(f)
    code={p:sha(home/p)for p in ('rolling_actor.py','actor_pairs.py','evidence.py','batch_vacancy.py')}
    previous={}
    for expected,key in prior_labels(condition,prior):
        f=e/'核验'/(slug(key)+'_rolling.json');data=read(f)
        must(data['condition']==expected and data['approved'] and data['program']==role['program']
            and data['code']==code and data['registration']==sha(e/'work'/(key+'.json')),'prerequisite')
        previous[key]=sha(f)
    reserve=sum(needed_disk(v['n'],360,1,1)for v in work)
    # Conservative even if all successor tickets are taken on a single lane.
    return dict(code=code,tag=tag,condition=condition,sources=role,width=n,unit=r,work=work,checks=reviewed,
        previous=previous,ordered_prior=prior,disk=reserve,topology=layout(),margin=EXTRA,
        design=sha(e/'基准/design02.json'),initial={v['case']:definitions[v['case']]for v in work},
        replicas={str(j):sha(d/'instances'/str(j)/'prepared.json')for j in range(1,n+1)},
        budget=dataclasses.asdict(Guard()),installation=sha(e/'基准/installation.json'))

def plan(tag,condition,until,prior):
    f=envroot('SKUL_EVIDENCE')/'work'/(slug(tag)+'.json')
    must(time.time()+1800<until<=time.time()+86400 and not f.exists(),'fresh')
    q=parameters(tag,condition,prior)
    save(f,dict(q,issued=stamp(),until=until))
    print('REGISTERED',tag,q['condition'],q['width'],len(q['work']),q['disk'])
def link(tag):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');q=read(p)
    correct=parameters(tag,q['condition'],q['ordered_prior'])
    must(q==dict(correct,issued=q['issued'],until=q['until']),'identity')
    return d,e,p,q,q['unit'],Guard(),e/'work'/(tag+'-receipts')
def sample(g,facts,peers,width,page,work,disk):
    a=allowance(g,facts,peers,width,EXTRA,work,disk)
    if facts['page_total']!=page:a['causes'].append('paging')
    return dict(facts=facts,peers=peers,bounds=a)
def window(rows):
    levels=[s['facts']['available']for s in rows]
    spread=max(levels)-min(levels)
    return dict(ok=len(rows)==8 and spread<=384 and not any(v['bounds']['causes']for v in rows),
                spread=spread,rows=rows)
def initial(d,e,p,q,r,g,book):
    checks=[];page=None
    for _ in range(6):
        idle(d,e,q,r)
        frames=[z['facts']for z in survey(d,e,8,.35,g)['readings']]
        if page is None:page=frames[0]['page_total']
        samples=[sample(g,v,[],r['width'],page,q['disk'],e.drive[0])for v in frames]
        checks.append(window(samples))
        if any('paging'in z['bounds']['causes']for z in samples)or ready(checks):break
    return dict(admitted=ready(checks),windows=checks,page=page,study=sha(p),at=stamp())
def ready(checks):
    return len(checks)>=2 and all(w['ok']for w in checks[-2:])

class Ring(Pool):
    def locate(self,ticket):
        with self.mutex:
            physical=self.place[ticket]
            must(1<=physical<=self.capacity and all(self.place[x]!=physical for x in self.live),'slot still live')
            return physical
    def inspect_lane(self,ticket,distinct=False):
        must(not distinct,'replicas')
        return super().inspect_lane(self.locate(ticket),False)
    def admit(self,ticket):
        selected=self.locate(ticket)
        return dict(super().admit(ticket),physical=selected)
    def reenter(self,ticket):
        meter=ResourceMeter([self.d,self.e]);checks=[]
        try:
            for _ in range(8):
                part=[]
                for j in range(8):
                    time.sleep(.35);self.protect()
                    with self.mutex:
                        self.locate(ticket)
                        s=meter.sample(True);peers=self.reservations()
                    part.append(sample(self.guard,s,peers,self.capacity,self.base_page,self.disk_forecast,self.e.drive[0]))
                    if s['page_total']!=self.base_page:break
                checks.append(window(part))
                if ready(checks)or s['page_total']!=self.base_page:break
        finally:meter.close()
        save(self.out/('reenter-%02d.json'%ticket),dict(ticket=ticket,at=stamp(),physical=self.place[ticket],
             accepted=ready(checks),windows=checks))
        must(ready(checks),'successor refused')

def options(q,j):
    a=argparse.Namespace(label=q['unit']['label'],case=j['case'],mode='auto',frames=j['n'],threads=1,batch=360,
       slots=q['width'],repeats=1,build=q['sources']['role'],extra={'LAB_ACTOR_RECEIPT':'1','LAB_CALLBACKS':'1','LAB_QUERY':'guarded'},
       tape=None,timeout=4000,emit=False,panel=None,envelope=None)
    validate_options(a)
    return a

def client(h,q,j,sync):
    i=j['ticket'];physical=h.place[i];r=q['unit'];opened=time.perf_counter()
    if i>q['width']:h.reenter(i)
    directory=h.out/('slot%02d'%i);directory.mkdir()
    save(directory/'start.json',q['initial'][j['case']]['wallet'])
    game=PlayerClient(h,i,directory,options(q,j))
    try:
        game.launch();must(game.binary==q['sources']['program'],'application')
        with h.mutex:
            _,proc=h.live[i]
            must(Path(proc.exe()).resolve()==h.d/'instances'/str(physical)/'Skul/Skul.exe','replica')
            before=proc.cpu_affinity();selected=cpus(q['topology'],r['placement'],i)
            must(set(selected)<=set(before),'permitted CPUs')
            proc.cpu_affinity(selected)
            actual=proc.cpu_affinity()
            must(sorted(actual)==selected,'cache group')
            save(directory/'placement.json',dict(physical=physical,initial=before,actual=actual,mode=r['placement']))
        if sync is not None:sync.wait(timeout=180)
        state=episode(game,directory,0)
    finally:status=game.close()
    must(status['exited']and status['profile_same']and status['removed']and not status['code']and
          not status['forced']and not status['error'],'exit')
    h.protect();h.locate(i)
    closed=time.perf_counter()
    record=dict(slot=i,physical=physical,records=[state],opened=opened,closed=closed,wall=closed-opened,
               cleanup=sha(directory/'exit.json'))
    save(directory/'released.json',record)
    return record

def dispatch(q,acquire,execute,cancel):
    width=q['width'];free=q['condition'].endswith('_free');limit=len(q['work'])
    title=threading.Barrier(width);wave=threading.Barrier(width)
    lock=threading.Lock();next_ticket=width+1;events=threading.Event()
    must(width>=2 and limit==2*width,'finite queue')
    def task(physical):
        nonlocal next_ticket
        result=[];ticket=physical
        try:
            while ticket<=limit:
                must(not events.is_set(),'stopping')
                acquire(ticket,physical)
                item=execute(q['work'][ticket-1],title if ticket<=width or not free else None)
                result.append(item)
                if not free:
                    if ticket>width:break
                    wave.wait(timeout=4000)
                    ticket+=width
                else:
                    with lock:
                        ticket=next_ticket;next_ticket+=1
            return result
        except BaseException:
            events.set();title.abort();wave.abort();cancel()
            raise
    with concurrent.futures.ThreadPoolExecutor(max_workers=width)as pool:
        jobs=[pool.submit(task,i)for i in range(1,width+1)]
        return sorted([v for job in jobs for v in job.result()],key=lambda x:x['slot'])

def child(tag):
    d,e,p,q,r,g,book=link(tag);idle(d,e,q,r)
    entry=read(book/'start.json')
    must(entry['study']==sha(p) and entry['admitted'],'initial')
    h=Ring(r['label'],r['width'],g);h.until=q['until'];h.extra=EXTRA;h.disk_forecast=q['disk'];h.place={}
    h.launching=TitleGate(h,r['depth'],r['gap'])
    def assign(ticket,physical):
        h.protect()
        with h.mutex:
            must(ticket not in h.place,'ticket reused')
            h.place[ticket]=physical
            h.locate(ticket)
    try:
        save(h.out/'manifest.json',dict(study=sha(p),intake=sha(book/'start.json'),program=q['sources']['program'],
                 settings=[vars(options(q,j))for j in q['work']],driver=sha(Path(__file__))))
        h.open();must(h.base_page==entry['page'],'page')
        t=time.perf_counter()
        rows=dispatch(q,assign,lambda job,sync:client(h,q,job,sync),lambda:h.halt('queue participant stopped'))
        elapsed=time.perf_counter()-t
        save(h.out/'launch-window.json',dict(depth=r['depth'],gap=r['gap'],entries=h.launching.history,code=sha(home/'staggered_boot.py')))
        save(h.out/'timing.json',dict(members=rows,wall=elapsed,at=stamp()))
    finally:h.close()
    must(not h.halted.is_set(),'halt')
def start(tag):
    ctx=link(tag);d,e,p,q,r,g,book=ctx;idle(d,e,q,r)
    book.mkdir();entry=initial(*ctx);save(book/'start.json',entry)
    if not entry['admitted']:
        print('HELD',tag,entry['windows'][-1]['rows'][-1]['bounds']);return
    print('START',0,r['label'],stamp(),flush=True);t=time.perf_counter()
    with (book/'controller.out').open('xb')as out:
        result=subprocess.run([sys.executable,'-B','-u',str(Path(__file__)),'child',tag],cwd=home,
          creationflags=subprocess.CREATE_NO_WINDOW,stdout=out,stderr=out)
    h=e/'实验'/r['label']
    save(book/'exit.json',dict(code=result.returncode,dispatch=time.perf_counter()-t,study=sha(p),at=stamp(),
        controller=sha(book/'controller.out'),sources={k:sha(h/k)for k in ('manifest.json','safety.json','timing.json',
         'preflight.json','launch-window.json')if (h/k).is_file()}))
    must(not result.returncode,'child error')
    print('PASS COMPLETE',tag,stamp())

def validate_windows(entry,g,q,e,page):
    windows=entry['windows'];must(ready(windows)and len(windows)<=8,'stable windows')
    for w in windows:
        restored=[]
        for s in w['rows']:
            must(len(s['peers'])<q['width'],'capacity')
            restored.append(sample(g,s['facts'],s['peers'],q['width'],page,q['disk'],e.drive[0]))
        must(w==window(restored),'sample proof')
def compare_reference(e,slot,job):
    if job['case']=='mirror':return None
    short=read(e/'核验/qs5_27_order.json')
    known=next(z for z in short['groups']if z['case']==job['case']and z['method']=='guarded')
    reference=e/'实验'/known['label']/'slot01'
    baseline=known['lanes'][0]
    def digest(f):
        with gzip.open(f,'rb')as stream:return hashlib.sha256(stream.read()).hexdigest()
    must(baseline['slot']==1 and sha(reference/'actions.bin')==baseline['actions'] and
      sha(reference/'states.jsonl.gz')==baseline['events']and sha(reference/'actor.f64')==baseline['frames']and baseline['comparable'],'reference')
    obs=compare(load_actor(reference),load_actor(slot))
    same=(obs['common_prefix']==obs['through']==job['n'] and sha(slot/'actions.bin')==baseline['actions']
      and digest(slot/'states.jsonl.gz')==digest(reference/'states.jsonl.gz'))
    return dict(source=known['label'],matched=same,observations=obs)

def review(tag):
    d,e,p,q,r,g,book=link(tag);width=r['width'];total=len(q['work']);folder=e/'实验'/r['label']
    entry=read(book/'start.json');exit=read(book/'exit.json');safe=read(folder/'safety.json')
    meta=read(folder/'manifest.json');pre=read(folder/'preflight.json');page=entry['page']
    must(entry['study']==exit['study']==meta['study']==sha(p)and exit['code']==0 and entry['admitted']and
         meta['intake']==sha(book/'start.json')and exit['controller']==sha(book/'controller.out')and
         len(exit['sources'])==5 and all(sha(folder/key)==v for key,v in exit['sources'].items()),'receipt')
    validate_windows(entry,g,q,e,page)
    must(pre['guard']==q['budget']and pre['slots_requested']==width and not pre['denied']and
      pre['facts']['page_total']==page and pre['projected_log_mib_per_lane']==q['disk'],'admission')
    must(safe['no_clients']and safe['save_unchanged']and safe['original_binaries_unchanged']and
       safe['admissions']==total and not safe['faults']and safe['resources']==sha(folder/'resources.jsonl'),'isolation')
    launch=replay_window(read(folder/'launch-window.json'),total,
        dict(cap=r['depth'],gap=r['gap'],code=sha(home/'staggered_boot.py')))
    launch['scope']='All boot windows including gaps until successor launches'
    timing=read(folder/'timing.json');members=timing['members']
    must([a['slot']for a in members]==list(range(1,total+1)) and meta['program']==q['sources']['program']and
        meta['driver']==sha(Path(__file__))and meta['settings']==[vars(options(q,k))for k in q['work']],'settings')
    base=min(a['records'][0]['monotone_begin']for a in members)
    reference=read(e/'实验/lookup_stages27_00/slot01/actor-config.json')
    fake=argparse.Namespace(guard=g,capacity=width,extra=EXTRA,disk_forecast=q['disk'],e=e,base_page=page)
    traces=[];segments=[];last={};free=q['condition'].endswith('_free')

    for item,j in zip(members,q['work']):
        i=item['slot'];lane=item['physical'];slot=folder/('slot%02d'%i)
        must(lane in range(1,width+1)and j['ticket']==i and read(slot/'released.json')==item and
             item['cleanup']==sha(slot/'exit.json')and read(slot/'placement.json')['physical']==lane and
             read(slot/'admission.json')['physical']==lane and item['closed']>item['opened'],'placement')
        if i<=width:must(lane==i,'first wave')
        else:
            successor=read(folder/('reenter-%02d.json'%i))
            must(successor['accepted']and successor['ticket']==i and successor['physical']==lane and
                last[lane]<=item['opened'],'prior close')
            validate_windows(successor,g,q,e,page)
            if not free:
                must(lane==i-width and max(a['closed']for a in members[:width])<=item['opened'],'wait all')
        last[lane]=item['closed']
        rec,=item['records']
        must(item['opened']<=rec['monotone_begin']<rec['monotone_end']<=item['closed'],'window')
        row=check_lane(folder,item,dict(q,initial=q['initial'][j['case']]),r,g,rec,base,fake,reference)
        must(row['n']<=j['n']and (row['cause']!='budget'or row['n']==j['n']),'end')
        row.update(budget=j['n'],physical=lane,scenario=j['case'],match=compare_reference(e,slot,j))
        traces.append(row);segments.append(Segment(lane,row['start'],row['end'],row['n'],row['controls_in_combat'],row['cause']))

    raw=list(readrows(folder/'resources.jsonl'))
    for frame in raw:
        tickets=list(map(int,frame['processes']))
        unique={members[i-1]['physical']for i in tickets}
        must(len(unique)==len(tickets)<=width,'observed lane collision')
    stats=budget(raw,[a['n']for a in traces])
    must(stats['page_range']==[page,page]and not stats['alarms']and not any(a['pressure']or a['early']for a in raw),'watcher')
    rates=combine(segments,inclusive=timing['wall'],dispatch=exit['dispatch'],expected_width=width)
    good=all(z['queries']['correct']and not z['not_confirmed']and z['cause']!='stop'and
             (z['match'] is None or z['match']['matched'])for z in traces)
    cpu=sum(a['cpu']for a in traces)
    result=dict(registration=sha(p),exit=sha(book/'exit.json'),code=q['code'],program=q['sources']['program'],
        condition=q['condition'],width=width,watch=safe['resources'],entry=sha(book/'start.json'),
        lanes=traces,approved=good,launch=launch,monitor=stats,wall=timing['wall'],dispatch=exit['dispatch'],rates=rates,
        cpu=cpu,cpu10k=cpu*10000/rates['controls'],scope='Finite fresh engineering clients. All intake and exit costs retained. Long trajectories may differ. No pure engine or victory inference.')
    f=e/'核验'/(tag+'_rolling.json')
    if f.exists():must(read(f)==result,'replay')
    else:save(f,result)
    print(tag,good,rates,round(cpu,2),round(stats['coincident'],2))
    print([(z['slot'],z['physical'],z['n'],z['cause'],z['admission'])for z in traces])
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(*sys.argv[2:4],float(sys.argv[4]),sys.argv[5:])
    elif sys.argv[1]=='child':child(sys.argv[2])
    elif sys.argv[1]=='check':review(sys.argv[2])
    else:start(sys.argv[1])
