"""Bounded original-Unity environment. One caller, one guarded local process.
All actions arrive from the caller after reset. No policy or learning component.
"""
from __future__ import annotations
from engine_bench import *
from tape_packet import pack,unpack,account,MAX
import itertools,copy
from capacity import survey
from evidence import readrows
import numpy as np

PROFILES=('castle','tree','hero','chimera','twins','combat','mirror','m0','plain','late')
MAX_FRAMES=1200000
def actions_input(values,offset,remaining):
    if type(values)is int:values=[values]
    data=pack(list(itertools.islice(values,MAX+1)),offset)
    must(data['frames']<=remaining,'packet would exceed remaining frame budget')
    return data
def prepare_config(program,case,limit,wire):
    must(program in ('streamwire26','framefeed26')and case in PROFILES and type(limit)is int and 1<=limit<=MAX_FRAMES,'scope')
    must(wire in ('text','dual','bin')and (wire=='text'or program=='streamwire26'),'transport')
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    c=read(e/'基准/design02.json')['cases'][case];m=d/'builds'/program
    sig=read(m/'engine-only.json')
    must(sig['program']==sha(m/'bin/SkulGym.dll')and sig['game']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll')and
      sig['reference']==read(e/'核验/rebuild14.json')['comparison']['second'],'installed workload')
    approved=read(e/'核验/feed_sizes26_review.json')
    must(approved['eligible']and approved['methods']['tape_packet.py']==sha(here/'tape_packet.py'),'frame order evidence')
    if program=='streamwire26':
        prior=read(e/'核验/wire_watch26_review.json')
        must(prior['conformant']and not prior['errors']and prior['bridge']==sig['program']and
            prior['methods']['state_wire.py']==sha(here/'state_wire.py')and prior['methods']['state_schema.json']==sha(here/'state_schema.json'),'wire conformance')
    flags=knobs(program,{})
    flags['LAB_FEED']='packet'
    if program=='streamwire26':flags['LAB_WIRE']=wire
    return dict(program=program,case=case,limit=limit,wire=wire,flags=flags,identity=sig['program'],scenario=c,
        manifest=sha(m/'engine-only.json'),design=sha(e/'基准/design02.json'),controller=sha(e/'基准/controller.json'),
        method=sha(Path(__file__)),engine=methods(),packet=sha(here/'tape_packet.py'))
def requirements(config):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');w=envroot('SKUL_REGISTER')
    must(not any(p.info['name']and p.info['name'].casefold()=='skul.exe'for p in psutil.process_iter(['name'])),'existing client')
    must(not any((path/'STOP').exists()for path in (d,e,w))and sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'manual or registered hold')
    must(not any(k in os.environ for k in ENV_KEYS),'ambient collector options')
    g=Guard();windows=[];ok=True
    forecast=needed_disk(config['limit'],1,1,1)
    for i in range(2):
        xs=[v['facts']for v in survey(d,e,8,.35,g)['readings']]
        tests=[allowance(g,x,[],1,1408,forecast,e.drive[0])for x in xs]
        available=[x['available']for x in xs]
        ok=ok and not any(q['causes']for q in tests)and max(available)-min(available)<=384
        windows.append(dict(host=xs,limits=tests))
    pages={x['page_total']for v in windows for x in v['host']}
    return dict(config=config,permitted=ok and len(pages)==1,resources=windows,guard=dataclasses.asdict(g),forecast=forecast,issued=stamp())

class NativePort:
    """The first state is available as reset_state on entering this context.
    Supply one integer or 1..960 masks. A full state is returned after every request.
    Do not keep the original Unity waiting for interactive user input.
    """
    def __init__(self,case='tree',limit=6000,*,wire='text',label=None,program='streamwire26'):
        self.config=prepare_config(program,case,limit,wire)
        self.label=slug(label or 'port_'+uuid.uuid4().hex[:16])
        self.frame=0;self.done=False;self.limit=limit;self.started=False;self.closed=False
        self.verified=False;self.reset_state=None;self.job=None;self.host=None;self.log=None;self.packets=None
        self.terminal='';self.times=[];self.issued=0;self.transitions=[];self.room=None;self.last_call=None
        self.ready=None;self.latest=None;self.request_time=0.;self.summary=None
    def __enter__(self):
        must(not self.started,'one cold session only');self.started=True
        c=self.config;e=envroot('SKUL_EVIDENCE')
        self.entry=e/'work'/(self.label+'.port.json')
        must(not self.entry.exists()and not(e/'实验'/self.label).exists(),'unique name')
        admission=requirements(c);save(self.entry,admission);must(admission['permitted'],'capacity')
        h=self.host=Pool(self.label,1,Guard());h.until=time.time()+7200;h.disk_forecast=admission['forecast'];h.extra=1408
        self.home=h.out;self.slot=h.out/'slot01';self.trace=self.slot/'e000'
        try:
            must(h.spec['cases'][c['case']]==c['scenario']and sha(h.design)==c['design'],'version changed')
            self.slot.mkdir();self.trace.mkdir()
            save(self.slot/'start.json',c['scenario']['wallet'])
            # This is an empty journal at launch. Packet mode never reads a preloaded tape.
            self.path=self.slot/'requested.bin';self.log=self.path.open('xb')
            self.packets=(self.trace/'replies.jsonl').open('x',encoding='utf8')
            opt=argparse.Namespace(label=self.label,mode='engine',threads=1,case=c['case'],build=c['program'],
                repeats=1,slots=1,frames=c['limit'],tape=str(self.path),batch=960,timeout=7200,panel=None,emit=False,
                envelope=None,extra=c['flags'])
            validate_options(opt)
            opts=vars(opt).copy();opts['tape']=None
            save(h.out/'manifest.json',dict(start=stamp(),options=opts,case=c['scenario'],driver=sha(here/'engine_run.py'),
              wrapper=sha(Path(__file__)),intake=sha(self.entry),source='caller masks received after reset, requested.bin'))
            h.open();must(h.base_page==admission['resources'][0]['host'][0]['page_total'],'page file changed')
            self.job=Game(h,1,self.slot,opt);self.job.launch()
            must(self.job.binary==c['identity']and self.path.stat().st_size==0,'fresh process')
            h.phase[1]='reset0';self.received=self._reset()
            self.reset_state=self.received
            return self
        except BaseException as ex:
            self.close(ex);raise
    def _reset(self):
        from pilot.options import verify_profile,choose_tech
        q=self.config['scenario'];payload=dict(q['request']);dm=payload['difficulty']
        must(payload['techMask']==choose_tech('all',dm,'auto',payload['clearedThrough']if dm>=0 else None),'technology')
        self.host.protect();before=one(self.job.proc);now=time.perf_counter()
        a=self.job.conn.call('reset',**payload)['state']
        self.reset_s=time.perf_counter()-now;self.ready=one(self.job.proc);self.setup_cpu=self.ready['cpu']-before['cpu']
        save(self.trace/'entry.json',a);verify_profile(a,dm,payload['techMask'])
        must(a['frame']==0 and a['room']==1 and a['seed']==payload['seed']and a['traits']==payload['traits']and not a['rookie']and
             not a.get('sensorError')and a['hp']==a['maxHp']and not a['kills']and not a['bossKills']and not a['items']and
             sorted(a['unlocked']or[])==sorted(q['wallet']['unlocked'])and a['darkQuartz']==q['wallet']['darkQuartz']and
             len(a['tech']or[])==payload['techMask'].bit_count(),'reset state')
        self.last_call=self.begin=time.perf_counter();self.start_cpu=time.process_time();self.wall_start=time.time()
        return a
    def step(self,keys):
        must(self.started and not self.closed and not self.done and self.reset_state is not None,'session not active')
        msg=actions_input(keys,self.frame,self.limit-self.frame)
        h=self.host;h.protect()
        start=time.perf_counter()
        must(start-self.last_call<1.25,'idle gap before packet')
        data=unpack(msg,self.frame)
        self.log.write(struct.pack('<%di'%len(data),*data));self.issued+=len(data)
        response=self.job.conn.call('auto',**msg)['state'];now=time.perf_counter()
        reached=response['frame'];count=reached-self.frame;cause=response.get('outcome')or('stop'if response['stop']else'')
        q=self.config['scenario']['request']
        must(0<count<=len(data)and (count==len(data)or cause)and response['difficulty']==q['difficulty']and
             response['traits']==q['traits']and not response.get('rookie')and not response.get('sensorError'),'applied extent')
        self.frame=reached;self.request_time+=now-start;self.times.append((now-start)*1000)
        self.last_call=now;self.latest=copy.deepcopy(response);self.stop_time=now
        phase=response['chapter'];room=response['room']
        h.phase[1]='%s/%s/%s'%(phase,room,reached)
        if self.room!=room:
            self.transitions.append([reached,room,phase,response.get('map')]);self.room=room
        self.packets.write(json.dumps([reached,count,now-self.begin,(now-start)*1000,room,response['hp'],response['damage'],response['taken'],
                 response.get('unityFrame'),response.get('bindFrame')],separators=(',',':'),allow_nan=False)+'\n')
        self.terminal=cause or('budget'if self.frame>=self.limit else'');self.done=bool(self.terminal)
        return response
    def _record(self):
        final=one(self.job.proc);elapsed=self.stop_time-self.begin
        if not self.terminal:self.terminal='caller_end'
        r=dict(case=self.config['case'],mode='engine',phase=0,frames=self.frame,steps=len(self.times),wall=elapsed,
         startup=self.job.current['startup'],reset=self.reset_s,reset_cpu=self.setup_cpu,begun=self.wall_start,finished=time.time(),
         monotone_begin=self.begin,monotone_end=self.stop_time,process_cpu=final['cpu']-self.ready['cpu'],
         host_cpu_total=time.process_time()-self.start_cpu,start_memory=self.ready,end_memory=final,
         rate=self.frame/elapsed,x60=self.frame/(60*elapsed),reply_ms=summary(self.times),request_seconds=self.request_time,
         rooms=self.transitions,terminal=self.terminal,state_reads=0,matching=0,
         endpoint={k:self.latest.get(k)for k in 'frame room seed chapter difficulty gold map hp maxHp shield taken damage healing kills bossKills playSeconds skull nextSkull items traits tech'.split()})
        save(self.trace/'latest.json',self.latest);save(self.trace/'result.json',r)
        row=dict(slot=1,records=[r],wall=time.time()-self.wall_start)
        save(self.home/'timing.json',dict(records=[row],frames=self.frame,interval=elapsed,rate=r['rate'],realtime=r['x60'],at=stamp()))
    def __exit__(self,typ,ex,tb):
        self.close(ex)
        return False
    def close(self,ex=None):
        if self.closed:return
        self.closed=True
        if not self.host:return
        try:
            if self.frame and ex is None:self._record()
            if not self.frame and ex is None:save(self.home/'empty.json',dict(at=stamp(),issued=self.issued))
            if ex is not None:save(self.home/'interrupted.json',dict(error=type(ex).__name__,used=self.frame,requested=self.issued,at=stamp()))
        finally:
            try:
                if self.packets:self.packets.close()
                if self.log:self.log.close()
            finally:
                try:
                    if self.job:self.job.close()
                finally:self.host.close()
        if ex is None and self.frame:
            self.summary=verify_run(self.label)
            self.verified=True
            save(self.home/'port-check.json',self.summary)
def verify_run(tag):
    e=envroot('SKUL_EVIDENCE');d=e/'实验'/slug(tag);f=d/'slot01';entry=e/'work'/(tag+'.port.json');s=read(entry)
    meta=read(d/'manifest.json');p=s['config'];q=read(d/'timing.json');n=q['frames'];filename=f/'requested.bin'
    must(meta['intake']==sha(entry)and meta['wrapper']==p['method']==sha(Path(__file__))and
       p['packet']==sha(here/'tape_packet.py')and p['engine']==methods()and meta['case']==p['scenario']and
       meta['options']['extra']==p['flags']and s['permitted'],'protocol')
    z,records=inspect_one(d,filename,p['identity'],1,p['limit']);t=records[0]
    packets=account((f/'packet-counts.bin').read_bytes(),n)
    must(meta['options']['threads']==1 and meta['options']['mode']=='engine'and meta['options']['build']==p['program']and p['limit']>=n and p['wire']in ('text','dual','bin'),'workload')
    must(t.num==packets['used']==n and packets['sent']*4==filename.stat().st_size and
          np.all(t('unityNext')[:-1]==t('unity')[1:])and not z['alarms']and not z['page_growth'],'delivery')
    reply=f/'e000/replies.jsonl';last=0;clock=0.;index=0
    for event in readrows(reply):
        at,count,now=event[:3]
        must(0<count<=packets['sizes'][index]and at==last+count and now>=clock,'return order')
        index+=1;last=at;clock=now
    must(index==packets['packets']and last==n,'missing responses')
    if p['program']=='streamwire26':
        a=read(f/'decode.json')
        must(a['fields']==368 and not a['field_errors']and a['samples']==(0 if p['wire']=='text'else index+1),'state coverage')
    packets.pop('sizes')
    return dict(intake=sha(entry),issued=sha(filename),replies=sha(reply),packets=packets,verified=z)
