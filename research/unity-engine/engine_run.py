"""Bounded local experiments. Native game and policy files are read-only.
No training, campaign evaluation, persistent service, login or automatic retry.
"""
from __future__ import annotations
import argparse,concurrent.futures,contextlib,ctypes,dataclasses,datetime,hashlib,json,math,os,shutil,socket,statistics,struct,subprocess,sys,threading,time,traceback,uuid
from pathlib import Path
from collections import Counter,deque
import psutil
from resources import Guard,PrivateJob,ResourceMeter,one
from capacity import ceiling,needed_disk,lane_memory
here=Path(__file__).resolve().parent
def envroot(k):
    d=Path(os.environ[k]).absolute()
    if not d.is_dir()or d!=d.resolve()or d==Path(d.anchor):raise ValueError(k)
    return d
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def save(p,x):
    data=(json.dumps(x,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=1)+'\n').encode()
    with p.open('xb')as f:f.write(data)
def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def must(x,s):
    if not x:raise RuntimeError(s)
def slug(x):
    import re
    must(re.fullmatch('[a-z][a-z0-9_-]{0,69}',x) is not None,'run name')
    return x
def summary(xs):
    if not xs:return dict(n=0)
    x=sorted(xs)
    def q(a):return x[math.ceil(len(x)*a)-1]
    return dict(n=len(x),mean=statistics.mean(x),median=statistics.median(x),p95=q(.95),p99=q(.99),maximum=x[-1])

class Controller:
    def __init__(self,label,slots=1,budget=None):
        self.d=envroot('SKUL_LAB');self.e=envroot('SKUL_EVIDENCE')
        self.native=envroot('SKUL_HOME')
        self.ref=self.d/'stage9b'
        self.cfg=self.e/'基准'
        self.design=self.cfg/'design02.json'
        self.spec=read(self.design)
        self.supplement=None
        self.ctrl=read(self.cfg/'controller.json');self.inst=read(self.cfg/'installation.json')
        self.stop=[self.d/'STOP',self.e/'STOP']
        if 'SKUL_REGISTER'in os.environ:
            old=envroot('SKUL_REGISTER')
            self.stop.append(old/'STOP')
            must(sha(old/'studies/nncontrast01/STOP')==self.ctrl['legacy_stop'],'earlier study changed')
        must(self.e!=self.d and self.native not in self.ref.parents and self.native not in self.d.parents,'isolation')
        must(self.spec['program']==self.ctrl['identity'] and self.spec['installation']==sha(self.cfg/'installation.json'),'frozen facts')
        for k,v in self.ctrl['files'].items():
            must(sha(self.ref/k)==v,'frozen source changed '+k)
        sys.path.insert(0,str(self.ref))
        from pilot import client
        self.lib=client
        must(client.ROOT==self.ref,'wrong transport')
        self.before=client.profile_hashes()
        self.native_files={k:sha(self.native/k)for k in ('Skul.exe','Skul_Data/Managed/Assembly-CSharp.dll','UnityPlayer.dll')}
        must(all(v==self.inst['files'][k]['sha']for k,v in self.native_files.items()),'original version mismatch')
        self.label=slug(label);self.out=self.e/'实验'/label
        self.out.mkdir(exist_ok=False)
        self.live={};self.launching=threading.Lock();self.mutex=threading.RLock()
        self.end=threading.Event();self.halted=threading.Event();self.faults=[];self.last_valid=None
        self.t0=time.monotonic();self.capacity=slots
        self.guard=budget or Guard()
        self.phase={};self.hist={};self.resources=ResourceMeter([self.d,self.e])
        self.file=(self.out/'resources.jsonl').open('x',encoding='utf8',buffering=1)
        self.poller=threading.Thread(target=self.watch,name='lab-resource-guard',daemon=True)
        self.thread_count={};self.footprints={};self.disk_forecast=0;self.entries=0;self.samples=0;self.last_scan=0;self.base_page=None
        self.held=0;self.first_warning=None
    def extra_panel(self,label):
        # Add new engineering stimuli without changing in-place registrations.
        file=self.cfg/(slug(label)+'.panel.json')
        must(file.resolve()==file and file.stat().st_size<2**20,'study directory')
        plan=read(file)
        must(plan['basis']==sha(self.design)and plan['controller']==self.ctrl['identity']and plan['kind']=='engineering-prefix','panel binding')
        cases=plan['cases']
        must(not self.spec['cases'].keys()&cases.keys()and len(cases)<=100,'duplicate starting condition')
        prior={v['request']['seed']for v in self.spec['cases'].values()}
        for k,v in cases.items():
            slug(k);q=v['request']
            must(q['seed']not in prior and -1<=q['difficulty']<=10 and not q['rookie']and not q['skipStory']and q['fps']==0,'panel rules')
            prior.add(q['seed'])
        self.spec['cases'].update(cases)
        self.supplement=sha(file)
    def protect(self):
        if self.last_valid is not None and not self.end.is_set() and time.monotonic()-self.last_valid>2.:
            self.halt('stale guard observation')
        must(self.before==self.lib.profile_hashes(),'save file changed')
        must(not any(p.exists()for p in self.stop),'stop requested')
        if self.halted.is_set():raise RuntimeError('lab stopped '+str(self.faults[:1]))
    def reservations(self):
        with self.mutex:
            return [round(p.memory_info().private/(1024**2))for child,p in self.live.values()if child.poll()is None]
    def unrelated(self):
        with self.mutex:
            owned={c.pid for c,_ in self.live.values()if c.poll()is None}
            for p in psutil.process_iter(['name']):
                if (p.info['name']or'').casefold()=='skul.exe' and p.pid not in owned:
                    return True
        return False
    def halt(self,why,immediate=False):
        self.halted.set()
        if len(self.faults)<8:self.faults.append(dict(at=stamp(),why=str(why)))
        if self.first_warning is None:self.first_warning=time.monotonic()
        if immediate or time.monotonic()-self.first_warning>16:
            # Only children started by this controller. Keep exact handles, never kill by name.
            with self.mutex:
                for child,_ in self.live.values():
                    if child.poll()is None:
                        with contextlib.suppress(OSError):child.terminate()
    def watch(self):
        from early_warning import EarlyWarning
        accelerated=EarlyWarning()
        failures=0
        while not self.end.wait(.24):
            try:
                s=self.resources.sample()
                with self.mutex:
                    states={}
                    for i,(child,p)in self.live.items():
                        if child.poll()!=None:continue
                        # Thread enumeration is diagnostic only. Refresh it separately.
                        # Private memory, peaks, CPU time, system commit and page file
                        # are freshly sampled at every guard check.
                        now=time.monotonic()
                        when,value=self.thread_count.get(p.pid,(0,None))
                        fresh=value is None or now-when>=5
                        try:r=one(p,None if fresh else value)
                        except psutil.NoSuchProcess:continue
                        if fresh:self.thread_count[p.pid]=(now,r['threads'])
                        r['thread_count_age']=0 if fresh else round(now-when,3)
                        if self.capacity>1 and time.monotonic()-self.footprints.get(i,0)>3:
                            self.footprints[i]=time.monotonic()
                            try:r.update(lane_memory(p))
                            except (psutil.Error,AttributeError,OSError):r['uss_unavailable']=True
                        states[i]={**r,'phase':self.phase.get(i,'init')}
                        values=self.hist.setdefault(p.pid,deque())
                        values.append((time.monotonic(),r['private']))
                        while len(values)>2 and values[-1][0]-values[1][0]>300:values.popleft()
                        seconds=values[-1][0]-values[0][0]
                        if seconds>295:
                            rate=60*(values[-1][1]-values[0][1])/seconds
                            states[i]['trend']=round(rate,2)
                            if rate>self.guard.growth_mib_min and r['private']>self.guard.instance*.82:self.halt('sustained growth')
                    s['processes']=states
                peers=[v['private']for v in states.values()]
                s['pressure']=self.guard.reasons(s,peers,False,self.base_page)
                at_slot=time.monotonic()
                elapsed=at_slot-self.last_valid if self.last_valid is not None else 0.
                s['sample_interval']=round(elapsed,5)
                if elapsed>2.:self.halt('telemetry gap')
                self.last_valid=at_slot
                s['early']=accelerated.sample(at_slot,s,self.guard)
                if s['early']:self.halt('rapid pressure '+str(s['early']))
                self.file.write(json.dumps(s,separators=(',',':'))+'\n')
                self.samples+=1
                if self.guard.emergency(s,peers):self.halt('critical '+str(s['pressure']),True)
                # Reservations constrain admission. Only actual pressure can retire an active worker.
                if self.guard.reasons(s,(),False,self.base_page)or any(v>self.guard.ceiling for v in peers):
                    self.held+=1
                    if self.held>=3:self.halt('actual pressure '+str(s['pressure']))
                else:self.held=0
                if time.monotonic()-self.last_scan>3:
                    self.last_scan=time.monotonic()
                    if self.unrelated():self.halt('unrelated Skul detected')
                    self.protect()
                if self.halted.is_set():self.halt('stopping')
                failures=0
            except Exception as ex:
                failures+=1
                self.halt(type(ex).__name__+': '+str(ex),failures>2)
    def open(self):
        import winreg
        self.protect()
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam\ActiveProcess')as reg:
            must(bool(winreg.QueryValueEx(reg,'ActiveUser')[0]),'Steam session inactive')
        must(not self.unrelated(),'another game active')
        time.sleep(.35)
        a=self.resources.sample(True);self.base_page=a['page_total']
        headroom=ceiling(self.guard,a,8,self.disk_forecast,self.e.drive[:1])
        opts=headroom['by_slots'][self.capacity]
        save(self.out/'preflight.json',dict(utc=stamp(),facts=a,denied=opts,slots_requested=self.capacity,guard=dataclasses.asdict(self.guard),
           design=sha(self.design),extra_panel=self.supplement,driver=sha(Path(__file__)),monitor=sha(here/'resources.py'),early_warning=sha(here/'early_warning.py'),envelope=sha(here/'envelope.py'),
           cohort=headroom,projected_log_mib_per_lane=self.disk_forecast,profiles_count=len(self.before),native=self.native_files,baseline=self.ctrl['identity']))
        must(not opts,'preflight denied '+repr(opts))
        self.last_valid=time.monotonic()
        self.poller.start()
    def close(self):
        self.end.set()
        if self.poller.is_alive():self.poller.join(timeout=6)
        self.file.close()
        self.resources.close()
        elapsed=time.monotonic()-self.t0
        with self.mutex:
            note=dict(utc=stamp(),no_clients=not self.live,save_unchanged=self.before==self.lib.profile_hashes(),
                      original_binaries_unchanged=all(sha(self.native/k)==h for k,h in self.native_files.items()),
                      samples=self.samples,admissions=self.entries,elapsed=elapsed,faults=self.faults,
                      resources=sha(self.out/'resources.jsonl'))
        save(self.out/'safety.json',note)
        must(note['no_clients']and note['save_unchanged']and note['original_binaries_unchanged'],'shutdown verification')
    def inspect_lane(self,slot,distinct=False):
        key='2-distinct'if distinct and slot==2 else str(slot)
        d=self.d/'instances'/key/'Skul'
        must(slot in range(1,self.capacity+1)and d.is_dir() and d.resolve()==d and d!=self.native,'lane')
        meta=read(d.parent/'prepared.json')
        must(meta['inst']==self.spec['installation'],'wrong sandbox')
        if distinct and slot==2:
            audit=read(self.e/'核验/sharing-setup.json')
            must(self.capacity==2 and meta.get('unique_assets') and sha(d.parent/'prepared.json')==audit['distinct'],'second lab copy')
        for k,v in self.inst['files'].items():
            p=d/k;st=p.stat()
            must(st.st_size==v['n'] and st.st_mtime_ns==meta['files'][k][0]and p.resolve().is_relative_to(d),'lane drift '+k)
        must(not any((d/'BepInEx/plugins').iterdir())and sha(d/'Skul_Data/Managed/Assembly-CSharp.dll')==self.lib.ASSEMBLY,'occupied lane')
        return d
    def admit(self,slot):
        self.protect()
        must(not self.unrelated(),'user game active')
        peers=self.reservations()
        must(len(peers)<self.capacity and slot not in self.live,'busy')
        meter=SystemForAdmission(self)
        state=meter
        causes=self.guard.reasons(state,peers,True,self.base_page)
        if causes:
            save(self.out/('denied-'+uuid.uuid4().hex[:12]+'.json'),dict(at=stamp(),slot=slot,sample=state,peers=peers,why=causes))
            raise RuntimeError('admission denied '+str(causes))
        return dict(at=stamp(),slot=slot,sample=state,peers=peers)
def SystemForAdmission(ctrl):
    # Independent sample; keep the background observer alive while copying files.
    meter=ResourceMeter([ctrl.d,ctrl.e])
    try:
        time.sleep(.2);return meter.sample(True)
    finally:meter.close()

def game_env(ctl,out,case,mode,overrides):
    env={k:v for k,v in os.environ.items()if not k.startswith(('PILOT_','SKULGYM_','LAB_','SKUL_','RISK_USE'))}
    env.update(PILOT_LOG=str(out),PILOT_ABLATION='full',PILOT_STYLE='auto',PILOT_ENDING='mirror',
               PILOT_RELIC='skip',PILOT_DARK_ONLY='no',PILOT_AVOID_ALTARS='',PILOT_MYTH='',PILOT_MOTION='search',PILOT_SKIP_GEAR='',
               PILOT_AVOID='forecast',PILOT_EVIDENCE_ONLY='yes',PILOT_EXPERIMENT='base',PILOT_MOTIONLOG='no',PILOT_FIT_OBSERVE='no',
               PILOT_DECISION_LOG='yes',RISK_USE='yes',SteamAppId='1147560',SteamGameId='1147560')
    for tag,name in dict(adapt='adapt',risk='risk',dodge='dodge',loadout='loadout',anticipation='anticipation',pool='pool',progress='progression',
                         transit='traverse',stress='stress',market='market',opening='opening',reach='reach').items():
        env['PILOT_'+tag.upper()]=str(ctl.ref/'models'/(name+'.json'))
    sys.path.insert(0,str(ctl.ref))
    from pilot.career import shopping
    cart=shopping(case['wallet'],'auto','curated',[],[])
    env['PILOT_COLLECTION']=json.dumps(cart,separators=(',',':'))
    env['LAB_MODE']=mode
    for key,value in overrides.items():
        must(key.startswith('LAB_')or key in ('PILOT_FIT_OBSERVE','PILOT_DECISION_LOG'),'disallowed environment override')
        env[key]=str(value)
    must('PILOT_NATIVE'not in env and 'PILOT_DESTINATION'not in env,'native profile guard')
    return env

class Game:
    def __init__(self,ctrl,slot,out,options):
        self.h=ctrl;self.i=slot;self.out=out;self.options=options
        self.job=None;self.child=None;self.proc=None;self.conn=None;self.path=None;self.bridge=None;self.binary=None;self.current={};self.installed=False
    def environment(self):
        cfg=self.options
        return game_env(self.h,self.out,self.h.spec['cases'][cfg.case],cfg.mode,cfg.extra)
    def launch(self):
        started=time.perf_counter()
        h=self.h;cfg=self.options
        with h.launching:
            distinct=cfg.extra.get('LAB_REPLICA')=='distinct'
            self.path=h.inspect_lane(self.i,distinct)
            binary=h.ref/'bin/SkulGym.dll' if cfg.build=='stock'else h.d/'builds'/slug(cfg.build)/'bin/SkulGym.dll'
            self.binary=sha(binary)
            if cfg.build=='stock':must(self.binary==h.ctrl['files']['bin/SkulGym.dll'],'original controller changed')
            else:
                receipt=read(binary.parent.parent/'manifest.json')
                must(self.binary==receipt['dll']and receipt['controller']==sha(h.cfg/'controller.json'),'overlay identity')
                if cfg.extra.get('LAB_WARM')=='1':
                    logger=binary.parent.parent/'src/Pilot.cs'
                    must(sha(logger)==receipt['sources']['Pilot.cs']and 'static void NewLog()'in logger.read_text(encoding='utf8'),'missing versioned episode writer')
            self.bridge=self.path/'BepInEx/plugins/SkulGym.Session.dll'
            allowed=cfg.mode in ('auto','step','rle','tape','read','plan','full','sample','witness','engine','learn','capture','branch')
            must(allowed and (cfg.build!='stock'or cfg.mode in ('auto','step','rle')),'experiment mode')
            env=self.environment()
            if cfg.tape:
                tape=Path(cfg.tape).resolve();must(tape.is_file()and tape.is_relative_to(h.e)and tape.stat().st_size<=1200000*4,'tape outside study')
                env['LAB_TAPE']=str(tape)
            import secrets
            token=secrets.token_hex(32)
            with socket.socket()as p:p.bind(('127.0.0.1',0));port=p.getsockname()[1]
            env.update(SKULGYM_TOKEN=token,SKULGYM_PORT=str(port))
            args=[str(self.path/'Skul.exe'),'-logFile',str(self.out/'player.log'),'-batchmode','-nographics']
            if cfg.threads:
                must(1<=cfg.threads<=psutil.cpu_count(),'worker count')
                args+=['-job-worker-count',str(cfg.threads)]
            pre=h.admit(self.i);pre['dll']=self.binary;pre['flags']=args[3:]
            save(self.out/'admission.json',pre)
            self.job=PrivateJob()
            with self.bridge.open('xb')as f:
                self.installed=True
                f.write(binary.read_bytes())
            must(sha(self.bridge)==self.binary,'DLL copy')
            t=time.perf_counter()
            with h.mutex:
                self.child=subprocess.Popen(args,cwd=self.path,env=env,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
                self.job.attach(self.child)
                self.proc=psutil.Process(self.child.pid)
                h.live[self.i]=(self.child,self.proc);h.entries+=1;h.phase[self.i]='boot'
            while time.perf_counter()-t<80:
                h.protect()
                if self.child.poll()!=None:raise RuntimeError('client exited during startup')
                if not self.conn:
                    try:self.conn=h.lib.Connection(port,token)
                    except OSError:time.sleep(.08);continue
                resp=self.conn.call('status')
                if resp.get('ready'):
                    must(resp['isolated']and resp['version']==h.inst['version'],'bridge isolation')
                    break
                time.sleep(.08)
            else:raise TimeoutError('client startup')
            if 'LAB_WIRE'in cfg.extra:
                from state_wire import ObservedChannel
                self.conn=ObservedChannel(self.conn,self.out)
            ready=time.perf_counter()
            self.current=dict(pid=self.child.pid,startup=ready-t,total_ready=ready-started,at_ready=one(self.proc),version=resp['version'],isolated=True)
            save(self.out/'ready.json',self.current)
    def close(self):
        h=self.h;start=time.perf_counter();forced=False;problem=''
        if self.child is not None:
            if self.conn:
                try:
                    if self.child.poll()is None:
                        self.conn.sock.settimeout(6);self.conn.call('quit')
                except Exception as ex:problem=type(ex).__name__
                with contextlib.suppress(Exception):self.conn.close()
            try:self.child.wait(timeout=12)
            except subprocess.TimeoutExpired:
                forced=True;self.child.terminate();self.child.wait(timeout=8)
        if self.job:self.job.close()
        with h.mutex:
            h.live.pop(self.i,None);h.phase.pop(self.i,None)
        if self.installed and self.bridge and self.bridge.is_file():
            must(self.bridge.resolve().is_relative_to(h.d/'instances')and sha(self.bridge)==self.binary,'session DLL drift')
            self.bridge.unlink()
        facts=dict(at=stamp(),quit=time.perf_counter()-start,profile_same=h.before==h.lib.profile_hashes(),
                   exited=self.child is None or self.child.poll()!=None,removed=self.bridge is None or not self.bridge.exists(),forced=forced,
                   error=problem,code=None if self.child is None else self.child.returncode)
        save(self.out/'exit.json',facts)
        must(facts['profile_same']and facts['exited']and facts['removed'],'client verification')
        return facts


def replay_mask(path,n):
    data=Path(path).read_bytes()
    must(len(data)%4==0 and n*4<=len(data),'replay length')
    v=[x[0]for x in struct.iter_unpack('<i',data[:n*4])]
    must(all(0<=x<262144 and x&3!=3 and x&12!=12 for x in v),'buttons')
    return v

def episode(game,folder,index,barrier=None):
    opt=game.options;ctl=game.h;spec=ctl.spec['cases'][opt.case];payload=dict(spec['request'])
    from pilot.options import verify_profile,choose_tech
    level=payload['difficulty']
    must(payload['techMask']==choose_tech('all',level,'auto',payload['clearedThrough'] if level>=0 else None),'registered technology unavailable')
    if index>0:
        must(opt.mode in ('step','rle','tape','engine','read','witness','branch')or
             (opt.mode in ('auto','full')and opt.extra.get('LAB_WARM')=='1'),'hot reset requires isolated logging')
    trace=folder/('e%03d'%index);trace.mkdir(exist_ok=False)
    ctl.phase[game.i]='reset'+str(index)
    cpu0=one(game.proc);t0=time.perf_counter()
    s=game.conn.call('reset',**payload)['state']
    t1=time.perf_counter();ready=one(game.proc)
    save(trace/'entry.json',s)
    verify_profile(s,level,payload['techMask'])
    must(s['frame']==0 and s['room']==1 and s['seed']==payload['seed'] and s['difficulty']==payload['difficulty']
            and s['traits']==payload['traits'] and not s.get('rookie')and not s.get('sensorError')
            and len(s.get('tech')or [])==payload['techMask'].bit_count(),'reset conditions')
    must(s['darkQuartz']==spec['wallet']['darkQuartz'] and sorted(s.get('unlocked')or[])==sorted(spec['wallet']['unlocked']),'wallet')
    must(s['hp']==s['maxHp']and not s['items']and not s['kills']and not s['bossKills'],'entry')
    if index>0:
        first=read(folder/'e000/entry.json')
        keys='chapter stage path node room map seed difficulty traits tech unlocked rookie hp maxHp items kills bossKills gold bones darkQuartz skull nextSkull'.split()
        diffs={k:[first.get(k),s.get(k)]for k in keys if first.get(k)!=s.get(k)}
        save(trace/'reset-check.json',dict(fields=keys,differences=diffs))
        must(not diffs,'visible start mismatch in '+str(sorted(diffs)))
    commands=replay_mask(opt.tape,opt.frames)if opt.tape else None
    series=opt.mode in ('step','rle')
    now=time.perf_counter;begin=now();host_start=time.process_time();old=s['frame'];jitter=[];samples=[];total=0;exceptions=0;reads=0;holds=0
    started_wall=time.time();last_room=0;rooms=[]
    # Keep expensive file output outside the timed loop apart from small, requested probes.
    stream=(trace/'per_step.jsonl').open('xb',buffering=1048576)if opt.emit else None
    ctl.phase[game.i]='active'
    try:
        while old<opt.frames:
            ctl.protect()
            count=min(opt.batch,opt.frames-old);fields={}
            if series:
                mask=commands[old] if commands else 0;fields={'mask':mask}
                if opt.mode=='step':count=1
                elif commands:
                    end=old+1
                    while end<old+count and commands[end]==mask:end+=1
                    count=end-old
            a=now()
            s=game.conn.call('step' if series else'auto',frames=count,**fields)['state']
            b=now()
            advance=s['frame']-old
            must(0<advance<=count and (advance==count or s['stop']or s['outcome']),'discontinuous controls')
            must(s['difficulty']==payload['difficulty']and s['traits']==payload['traits']and not s.get('rookie')and not s.get('sensorError'),'state drift')
            if series and s.get('sampled',0):
                reads+=1;holds+=int(s['held']==mask)
            if s['room']!=last_room:rooms.append([s['frame'],s['room'],s['chapter'],s['map']]);last_room=s['room']
            ctl.phase[game.i]='%s/%s/%s'%(s['chapter'],s['room'],s['frame'])
            if stream:stream.write(json.dumps(s,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()+b'\n')
            latency=(b-a)*1000;jitter.append(latency);total+=advance
            if len(samples)<50000:samples.append([s['frame'],advance,b-begin,latency,s['room'],s['hp'],s['damage'],s['taken'],s.get('unityFrame'),s.get('bindFrame')])
            old=s['frame']
            if s.get('outcome')or s.get('stop'):break
            if b-begin>opt.timeout:raise TimeoutError('workload budget')
        end=now();cpu1=one(game.proc)
    finally:
        if stream:stream.close()
    elapsed=end-begin
    save(trace/'latest.json',s);save(trace/'batches.json',samples)
    result=dict(phase=index,mode=opt.mode,case=opt.case,startup=game.current['startup'],reset=t1-t0,reset_cpu=ready['cpu']-cpu0['cpu'],
           begun=started_wall,finished=time.time(),monotone_begin=begin,monotone_end=end,wall=elapsed,process_cpu=cpu1['cpu']-ready['cpu'],host_cpu_total=time.process_time()-host_start,
           start_memory=ready,end_memory=cpu1,steps=len(jitter),frames=total,rate=total/elapsed,x60=total/elapsed/60,
           state_reads=reads,matching=holds,reply_ms=summary(jitter),request_seconds=sum(jitter)/1000,rooms=rooms,terminal=s['outcome']or('stop'if s['stop']else'budget'),
           endpoint={k:s.get(k)for k in 'frame room seed chapter difficulty gold map hp maxHp shield taken damage healing kills bossKills playSeconds skull nextSkull items traits tech'.split()})
    if series:must(holds==reads,'command readback disagreement')
    save(trace/'result.json',result)
    print('DONE',folder.name,index,opt.mode,total,round(result['rate'],2),'fps',round(result['reset'],3),'reset',result['terminal'],flush=True)
    return result

def client_run(h,slot,opt,barrier):
    name='slot%02d'%slot;d=h.out/name;d.mkdir(exist_ok=False)
    save(d/'start.json',h.spec['cases'][opt.case]['wallet'])
    job=Game(h,slot,d,opt);records=[];beg=time.time()
    try:
        job.launch()
        # Synchronize at the title, before a playable world exists. Waiting at frame
        # zero would cross the idle timeout and bias clock or physics comparisons.
        if barrier:barrier.wait(timeout=150)
        for j in range(opt.repeats):
            h.protect();records.append(episode(job,d,j))
    except BaseException as exc:
        if barrier:barrier.abort()
        h.halt('slot %s %s'%(slot,type(exc).__name__))
        save(d/'failure.json',dict(at=stamp(),kind=type(exc).__name__,message=str(exc)[:600],details=traceback.format_exc()[-1700:]))
        raise
    finally:status=job.close()
    must(not status['forced']and status['code']==0 and not status['error'],'unclean exit')
    if opt.extra.get('LAB_WARM')=='1':
        for i,item in enumerate(records):
            folder=d/('sample-%03d'%i);trace=d/('e%03d'%i)
            must(folder.is_dir()and folder.resolve()==folder,'missing session')
            tape=folder/'actions.bin'
            must(tape.stat().st_size==4*item['frames']and read(folder/'latency.json')['frames']==item['frames'],'incomplete session log')
            if opt.tape:must(Path(opt.tape).read_bytes()[:4*item['frames']]==tape.read_bytes(),'replayed input stream mismatch')
            save(trace/'evidence.json',dict(files={p.name:sha(p)for p in folder.iterdir()if p.is_file()}))
    if 'LAB_WIRE'in opt.extra:
        q=read(d/'decode.json')
        must(not q['field_errors'],'wire equivalence failed')
        if opt.extra['LAB_WIRE']!='text':must(q['samples']==sum(r['steps']+1 for r in records),'wire coverage')
    return dict(slot=slot,records=records,wall=time.time()-beg)
def validate_options(opt):
    must(0<opt.frames<=1200000 and 0<opt.batch<=1200 and 0<opt.repeats<=50 and 0<opt.slots<=8 and 1<=opt.timeout<=7200,'bounds')
    if opt.mode in ('tape','read','plan','witness','capture','branch','full','engine'):must(opt.tape,'replay input required')
    if opt.mode in ('auto','learn'):must(not opt.tape,'cannot combine live decisions with tape')
    if opt.extra.get('LAB_RENDER','1')!='1':raise ValueError('end-of-frame dependencies require full callback cadence')
    if opt.extra.get('LAB_NO_CAPTURE')=='1':
        must(opt.extra.get('LAB_CLOCK')=='native'and opt.extra.get('LAB_PACE')=='60','uncaptured reference needs pacing')
    if opt.mode=='step' and opt.emit:must(opt.frames<=60000,'per-step journal budget')
    if opt.extra.get('LAB_WARM')=='1':
        must(opt.mode in ('full','auto')and opt.build!='stock'and opt.extra.get('PILOT_DECISION_LOG')!='no','rotated logs only')
    if opt.repeats>1 and opt.mode in ('full','auto'):
        must(opt.extra.get('LAB_WARM')=='1','immutable per-episode streams required')
    if opt.mode in ('step','rle')and opt.build!='stock':must(not opt.tape or Path(opt.tape).exists(),'tape')
def run(opt):
    validate_options(opt)
    budget=None
    if getattr(opt,'envelope',None):
        from envelope import checked
        budget=checked(envroot('SKUL_LAB'),envroot('SKUL_EVIDENCE'),opt)
    h=Controller(opt.label,opt.slots,budget=budget)
    h.disk_forecast=needed_disk(opt.frames,1 if opt.mode in ('step','rle')else opt.batch,opt.repeats,1,
       opt.mode=='witness'or opt.extra.get('LAB_JSON')=='1',opt.emit)
    if getattr(opt,'panel',None):h.extra_panel(opt.panel)
    must(opt.case in h.spec['cases'],'unknown profile')
    opts=vars(opt).copy()
    if opt.tape:opts['tape']=dict(sha=sha(Path(opt.tape)),bytes=Path(opt.tape).stat().st_size)
    save(h.out/'manifest.json',dict(start=stamp(),options=opts,case=h.spec['cases'][opt.case],driver=sha(Path(__file__))))
    try:
        h.open()
        barrier=threading.Barrier(opt.slots)if opt.slots>1 else None
        results=[]
        with concurrent.futures.ThreadPoolExecutor(max_workers=opt.slots)as pool:
            futures=[pool.submit(client_run,h,k,opt,barrier)for k in range(1,opt.slots+1)]
            for f in futures:results.append(f.result())
        records=[rec for group in results for rec in group['records']]
        duration=max(x['monotone_end']for x in records)-min(x['monotone_begin']for x in records)
        total=sum(x['frames']for x in records)
        end=dict(records=results,interval=duration,frames=total,rate=total/duration,realtime=total/(60*duration),at=stamp())
        save(h.out/'timing.json',end)
    finally:h.close()
    must(not h.halted.is_set(),'safety boundary')
    print('PASS exit, save and isolation',opt.label,total,'rate',round(end['rate'],2),flush=True)
def parse():
    a=argparse.ArgumentParser()
    a.add_argument('label');a.add_argument('--case',default='combat');a.add_argument('--build',default='stock')
    a.add_argument('--mode',default='auto');a.add_argument('--batch',type=int,default=960)
    a.add_argument('--frames',type=int,default=12000);a.add_argument('--slots',type=int,default=1);a.add_argument('--repeats',type=int,default=1)
    a.add_argument('--timeout',type=int,default=2100);a.add_argument('--threads',type=int,default=0)
    a.add_argument('--envelope');a.add_argument('--panel');a.add_argument('--tape');a.add_argument('--emit',action='store_true')
    a.add_argument('--extra',type=json.loads,default={})
    return a.parse_args()
if __name__=='__main__':run(parse())
