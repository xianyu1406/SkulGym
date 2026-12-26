"""Finite resource-aware dispatch into the original registered queue.

Only eligibility and supervision are external. The child executes the same nn_grid.one
routine, controller, DLL, game, case and tracing protocol. No automatic replay.
"""
from custody import *
from resources import Guard,ResourceMeter,PrivateJob,M
from early_warning import EarlyWarning
from intake_alignment import evaluate
from admission import capacity
from collections import deque,Counter
import subprocess,math,threading,dataclasses,winreg,traceback
G=Guard()
EXTRA=1408
def identity():
    return {k:sha(ROOT/k)for k in ('formal.py','custody.py')}|{k:sha(ENGINE/k)for k in ('resources.py','early_warning.py','intake_alignment.py')}
def check_steam():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam\ActiveProcess')as key:
        must(bool(winreg.QueryValueEx(key,'ActiveUser')[0]),'Steam sign-in required')
def held():
    return any(f.exists()for f in (S/'STOP',W/'STOP',D/'STOP',E/'STOP',A/'STOP'))
def assess(v,peers,page,slots):
    warning=G.reasons(v,peers,True,page)
    need=G.instance+sum(max(0,G.instance-x)for x in peers)
    extra=min(v['available']-max(G.commit,math.ceil(.09*v['limit'])),v['free']-G.ram)-need
    if extra<EXTRA:warning.append('extra reserve')
    if v['cpu']>55:warning.append('interactive load')
    if v['page_total']!=page:warning.append('paging')
    if v['gpu_free']<G.gpu+slots*G.device_start:warning.append('gpu')
    if min(v['storage'].values())<G.data_disk+slots*256:warning.append('output')
    return dict(reasons=warning,margin=extra-EXTRA)
def plan(label,through,maximum,until):
    must(1<=maximum<=5 and 95<=through<=1100 and time.time()<until,'bounds')
    check_steam();check_idle()
    q=read(A/'baseline.json');spec,db=registrations()
    must(q['sha']==sha(S/'design.json')and files()==q['source'],'version')
    units=[];closed={}
    for offset,(tag,index) in enumerate(spec['order'][:through],1):
        d,r=db[tag];name=r['jobs'][index]['name'];f=d/'receipts'/(name+'.json')
        if f.exists():
            rec=read(f)
            if name==q['paused']and rec['status']=='user_stop':
                must(sha(f)==q['receipts'][name],'pause changed')
            else:
                must((d/'assigned'/name).exists()and rec['status']!='user_stop'and rec['policy']==q['policy'],'unreconciled receipt')
                if name in q['receipts']and name!=q['paused']:must(sha(f)==q['receipts'][name],'history changed')
                closed[name]=sha(f);continue
        must(name==q['paused']or not(d/'assigned'/name).exists(),'old unresolved case')
        units.append(dict(position=offset,tag=tag,index=index,name=name,original_case=r['cases'][index]['case'],
                          registration=sha(d/'registration.json')))
    must(units and len(units)+len(closed)==through,'worklist')
    save(A/(label+'.json'),dict(issued=utc(),design=q['sha'],baseline=sha(A/'baseline.json'),previous=closed,
        slots=maximum,jobs=units,through=through,until=until,guard=dataclasses.asdict(G),extra=EXTRA,methods=identity(),
        meaning='Complete deployment outcomes only. Audit holds stay separate. No controller changes. Closed receipts fixed at entry. Supervision costs and queue waits are retained.'))
    print('PLANNED',len(units),'through',through,units[0]['name'],units[-1]['name'])
def once(slot,d,r,unit,suffix,out):
    name=unit['name'];f=d/'assigned'/name
    must(not (d/'receipts'/(name+'.json')).exists()and not any(x.exists()for x in
        (W/'runs'/name,W/'profiles'/('controlled-'+name+'.json'),W/(name+'.stop'),W/(name+'.log'),W/(name+'.err'),
         d/'attempt_costs'/(name+'-'+suffix+'.json'))),'occupied '+name)
    must(not(d/'STOP').exists()and not(S/('STOP'+str(slot))).exists()and not held(),'stop')
    must(not lanes.busy(slot)and not(lanes.private(slot).parent/'process.json').exists(),'unverified client')
    if suffix=='resume03':
        q=read(A/'baseline.json')
        must(q['paused']==name and q['slot']==slot and sha(f)==q['allocated'][name]and
             sha(d/'paused'/(name+'-2')/'receipt.json')==q['receipts'][name],'archived attempt')
    else:
        with f.open('x',encoding='utf8')as w:json.dump(dict(time=time.time(),index=unit['index'],lane=slot),w)
    args=[sys.executable,'-B','-u',str(W/'nn_grid.py'),'one',unit['tag'],str(slot),str(unit['index'])]
    env={k:v for k,v in os.environ.items()if not k.startswith(('LAB_','PILOT_','SKULGYM_','RISK_USE'))}
    j=PrivateJob()
    with (W/(name+'.log')).open('xb')as stdout,(W/(name+'.err')).open('xb')as stderr:
        worker=subprocess.Popen(args,cwd=W,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=stdout,stderr=stderr)
        try:j.attach(worker)
        except BaseException:
            if worker.poll()is None:worker.terminate();worker.wait(timeout=10)
            j.close();raise
    return worker,j
class Trial:
    def __init__(self,slot,unit,d,r,out,screen,resume):
        self.slot=slot;self.unit=unit;self.d=d;self.r=r;self.name=unit['name'];self.out=out
        self.suffix='resume03'if self.name==resume else'first'
        self.start=time.monotonic();self.utc=utc();self.game=None;self.readied=False;self.stop=0
        self.c=Counter();self.first=None;self.last=None;self.history=deque();self.threadage=0
        save(out/(self.name+'.intake.json'),dict(unit=unit,assigned=slot,screen=screen,time=self.utc,suffix=self.suffix))
        self.proc,self.job=once(slot,d,r,unit,self.suffix,out)
        self.child=psutil.Process(self.proc.pid)
    def measure(self,now,procs):
        if self.proc.poll()is not None:return None
        try:
            t=self.child.cpu_times();self.c['runner_cpu_observed']=max(self.c['runner_cpu_observed'],t.user+t.system)
        except psutil.NoSuchProcess:return None
        if self.game is None:
            for p in procs:
                if p.ppid()==self.proc.pid and Path(p.exe()).resolve()==lanes.private(self.slot)/'Skul.exe':
                    self.game=p;break
        if self.game is None:return None
        try:
            p=self.game;m=p.memory_info();t=p.cpu_times()
            if now-self.threadage>8:
                try:self.c['thread_peak']=max(self.c['thread_peak'],p.num_threads())
                except (psutil.Error,OSError):self.c['thread_unavailable']+=1
                self.threadage=now
            cpu=t.user+t.system
            self.c['cpu_observed']=max(cpu,self.c['cpu_observed']);self.c['memory_observed']=max(m.peak_wset,self.c['memory_observed'])
            self.c['private_peak_observed']=max(m.peak_pagefile,self.c['private_peak_observed'])
            self.c['process_observations']+=1
            self.first=now-self.start if self.first is None else self.first;self.last=now-self.start
            private=m.private/M
            self.history.append((now,private))
            while len(self.history)>2 and now-self.history[1][0]>=300:self.history.popleft()
            v=self.history[0];slope=(private-v[1])*60/(now-v[0])if now-v[0]>=295 else 0.
            f=lanes.private(self.slot).parent/'process.json'
            if not self.readied and f.exists():
                a=read(f);must(a['worker']==self.proc.pid and a['pid']==p.pid and a['isolated']and abs(a['created']-p.create_time())<.08,'identity')
                self.readied=True
            return dict(private=round(private,2),rss=round(m.rss/M,2),peak=round(m.peak_pagefile/M,2),cpu=cpu,ready=self.readied,slope=round(slope,3))
        except psutil.NoSuchProcess:return None
    def request(self,why):
        if self.stop:return
        self.stop=time.monotonic()
        f=W/(self.name+'.stop')
        if not f.exists():
            with f.open('x',encoding='utf8')as u:u.write('Protected termination '+why+' '+utc())
        print('STOP REQUEST',self.name,why,utc(),flush=True)
    def close(self):
        rc=self.proc.poll();must(rc is not None,'unclosed')
        self.job.close()
        for k in ['cpu_observed','runner_cpu_observed','memory_observed','private_peak_observed','thread_peak','process_observations']:
            self.c[k]+=0
        z=dict(name=self.name,trial=self.suffix,started=self.utc,finished=utc(),wall=time.monotonic()-self.start,slot=self.slot,exit_code=rc,
          first_process=self.first,last_process=self.last,measurement='Independent Windows private client sampling. CPU lower bound. Monitor and offline verification timed separately.',**self.c)
        q=self.d/'attempt_costs'/(self.name+'-'+self.suffix+'.json')
        save(q,z)
        r=self.d/'receipts'/(self.name+'.json');h=W/'runs'/self.name
        checked=False;details={}
        if not rc and r.exists():
            t=read(r);info=read(h/'result.json');v=read(h/'planmeta.json');a=read(h/'latency.json');s=info['safety']
            must(t['policy']==self.r['policy']and t['registration']==self.unit['registration']and
                t['order']==self.unit['index']and t['name']==self.name and t['assigned_lane']==self.slot and
                v['cell']==self.r['cell']and v['mask']==self.r['mask']and not v['validation']and
                a['frames']==t['inputs']and all(not x or self.r['mask']&(1<<j)for j,x in enumerate(a['calls'])),'cell')
            must(info['isolated']and all(s[k]for k in ('removed','game_exited','save_unchanged')),'safety')
            if self.suffix=='resume03':must(t['scenario']==read(A/'baseline.json')['scenario'],'same start')
            checked=t['verified']and t['matched']==t['probes']>0 and t['status']in ('victory','stalled','death','limit')
            details=dict(receipt=sha(r),status=t['status'],frames=t['inputs'],seconds=t['wall_seconds'],safety=s,issues=t['issues'])
        must(not (lanes.private(self.slot).parent/'process.json').exists()and not any((lanes.private(self.slot)/'BepInEx/plugins').iterdir()),'residual')
        save(self.out/(self.name+'.closed.json'),dict(when=utc(),checked=checked,attempt=sha(q),cost=z,unit=self.unit,**details))
        print('CLOSED',self.unit['position'],self.name,rc,checked,details.get('status'),details.get('frames'),round(z['wall'],2),utc(),flush=True)
        return checked
def games():
    return [p for p in psutil.process_iter(['name'])if (p.info['name']or'').lower()=='skul.exe']
def active_peers(pool):
    data={}
    for i,x in pool.items():
        if x.game is None or not x.readied or x.proc.poll()is not None:return None
        try:data[i]=x.game.memory_info().private
        except psutil.NoSuchProcess:return None
    return data
def launch(label):
    f=A/(label+'.json');spec=read(f);q=read(A/'baseline.json')
    must(spec['methods']==identity()and spec['baseline']==sha(A/'baseline.json')and spec['design']==sha(S/'design.json')and
         q['source']==files()and read(A/'restored.json')['old']==sha(A/'baseline.json'),'verified handoff')
    check_steam();check_idle();top,db=registrations()
    must(not held()and time.time()<spec['until'],'permission or window')
    sys.path.insert(0,str(W/'stage9b'))
    from pilot.client import profile_hashes
    reference=profile_hashes()
    for k,h in spec['previous'].items():must(sha(db[k.split('-')[0]][0]/'receipts'/(k+'.json'))==h,'previous result')
    out=A/label;out.mkdir()
    meter=ResourceMeter([W,N]);guard=EarlyWarning()
    pool={};entries=[];queue=deque(spec['jobs']);pending=[];initial=time.monotonic();last_call=initial;last_emit=0.;prior=None
    cap=spec['slots'];stop=None;next_start=0;last_sample=0;last_scan=0;had_pressure=False
    samplefile=(out/'resources.jsonl').open('x',encoding='utf8',buffering=1)
    def setstop(reason):
        nonlocal stop
        if stop is None:stop=reason;print('DRAIN',reason,utc(),flush=True)
    def abort(reason,urgent=False):
        setstop(reason)
        for x in pool.values():
            x.request(reason)
            if urgent and x.game is not None and x.game.is_running():
                try:x.game.terminate()
                except psutil.NoSuchProcess:pass
    try:
        while queue or pool:
            time.sleep(.275)
            now=time.monotonic()
            if held()or(A/(label+'.stop')).exists():abort('stop requested')
            if (A/'DRAIN').exists()or time.time()>spec['until']:setstop('allocation end')
            for slot,x in list(pool.items()):
                if x.proc.poll()is not None:
                    pool.pop(slot)
                    if not x.close():setstop('terminal requires review')
                    pending=[];next_start=now+1.
            if stop and not pool:break
            if not queue and not pool:break
            upcoming=bool(queue and len(pool)<cap and now>=next_start and not stop)
            slots=[i for i in range(1,cap+1)if i not in pool and not (S/('STOP'+str(i))).exists()]
            if not slots:upcoming=False
            probes=games()if now-last_scan>.9 or any(t.game is None for t in pool.values())else None
            seen={}
            for i,x in pool.items():
                try:t=x.measure(now,probes or [])
                except psutil.NoSuchProcess:t=None
                if t is not None:seen[i]=t
                if x.stop and now-x.stop>30 and x.proc.poll()is None:abort('private stop timeout',True)
                if not x.readied and now-x.start>150:abort('no startup')
                h=W/'runs'/x.name/'latest.json'
                if now-x.start>180 and (not h.exists()or time.time()-h.stat().st_mtime>180):abort('stalled client')
            if probes is not None:
                known={x.game.pid for x in pool.values()if x.game is not None}
                if any(p.pid not in known and p.is_running()for p in probes):abort('unrelated game')
                if profile_hashes()!=reference:abort('profile changed')
                last_scan=now
            fact=meter.sample(force=upcoming)
            if prior is None:prior=fact['page_total']
            peers=[r['private']for r in seen.values()]
            hard=G.reasons(fact,(),False,prior)
            quick=guard.sample(now,fact,G)
            if G.emergency(fact,peers):abort('emergency',True)
            elif hard or quick or any(v['private']>G.ceiling or(v['slope']>G.growth_mib_min and v['private']>.82*G.instance)for v in seen.values()):
                abort('pressure '+str(hard+quick))
            if pool and now-last_call>2:abort('watchdog gap')
            last_call=time.monotonic()
            if stop and not pool:break
            if pool or now-last_sample>5:
                samplefile.write(json.dumps(dict(**fact,active=seen,alarms=hard+quick,slots={i:x.name for i,x in pool.items()}),separators=(',',':'))+'\n')
                last_sample=now
            if upcoming and not stop:
                t0=time.perf_counter();a=active_peers(pool)
                memory=meter.os.snapshot();b=active_peers(pool);span=time.perf_counter()-t0
                if a is None or b is None:pending=[];continue
                credit,issue=evaluate(a,b,span,G.ceiling)
                state=dict(fact,**memory)
                test=assess(state,credit or [],prior,len(pool)+1)
                if issue or test['reasons']or any(not x.readied or now-x.start<15 for x in pool.values()):
                    pending=[]
                    if now-last_emit>45:
                        print('WAIT',len(pool),len(queue),state['free'],state['available'],test,utc(),flush=True);last_emit=now
                    if not pool and now-initial>600 and not entries:setstop('no eligible capacity')
                    continue
                pending=(pending+[dict(limits=test,peers=credit,skew=span,observed=state,when=utc())])[-16:]
                if len(pending)<16:continue
                values=[item['observed']['available']for item in pending]
                if max(values)-min(values)>384:continue
                record=queue[0];name=record['name'];d,r=db[record['tag']]
                slot=slots[0]
                if name==q['paused']:slot=q['slot'];must(slot in slots,'registered recovery lane')
                with lanes.mutex('start.lck',4):
                    check_steam()
                    must(not held()and time.time()<spec['until']and not(A/'DRAIN').exists(),'stop while claiming')
                    must(not list((W/'lanes/queue').glob('*.wait'))and not lanes.busy(slot),'lane ownership')
                    must(sha(d/'registration.json')==record['registration']and sha(S/'design.json')==q['sha']and identity()==spec['methods'],'frozen')
                    must(top['order'][record['position']-1]==[record['tag'],record['index']]and r['jobs'][record['index']]['name']==record['name'],'assignment order')
                    if not capacity(W/'lanes')['admit']:pending=[];continue
                    x=Trial(slot,record,d,r,out,pending,q['paused'])
                    pool[slot]=x;queue.popleft();entries.append(record['position'])
                    print('START',record['position'],name,slot,state['free'],state['available'],utc(),flush=True)
                pending=[];next_start=now+15.
        must(not pool and profile_hashes()==reference,'exit verification')
        print('END',label,'entered',len(entries),'left',len(queue),stop,utc(),flush=True)
    except BaseException as exc:
        print('MONITOR ERROR',type(exc).__name__,str(exc)[:220],flush=True)
        abort('monitor exception')
        for x in list(pool.values()):
            try:x.proc.wait(timeout=35)
            except subprocess.TimeoutExpired:
                if x.game is not None and x.game.is_running():x.game.terminate()
                try:x.proc.wait(timeout=15)
                except subprocess.TimeoutExpired:x.job.close()
            if x.proc.poll()is not None and not(x.d/'attempt_costs'/(x.name+'-'+x.suffix+'.json')).exists():
                try:x.close()
                except Exception:pass
        raise
    finally:
        samplefile.close();meter.close()
        save(out/'exit.json',dict(at=utc(),elapsed=time.monotonic()-initial,entered=entries,reason=stop,left=[z['position']for z in queue],
            trace=sha(out/'resources.jsonl'),profiles_unchanged=profile_hashes()==reference,identity=sha(f)))
if __name__=='__main__':
    with lanes.mutex('resume-formal.lck'):
        if sys.argv[1]=='start':launch(sys.argv[2])
        elif sys.argv[1]=='plan':plan(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),float(sys.argv[5]))
        else:raise ValueError('operation')
