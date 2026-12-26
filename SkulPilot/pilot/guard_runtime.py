"""Opt-in monitoring for a single local native-save player.
No service, remote process, system changes or recovery job.
"""
from __future__ import annotations
from contextlib import contextmanager
from contextvars import ContextVar
from collections import deque
from dataclasses import asdict
from pathlib import Path
import os,sys,time,json,threading,math,uuid

_CURRENT = ContextVar('native_player_host', default=None)
MODES=('standard','guarded','single','scene-check','scene')
BURST=2752

@contextmanager
def select(mode='standard', stops=()):
    if mode not in MODES:
        raise ValueError('未知运行方式')
    paths=tuple(Path(p).absolute()for p in stops)
    token=_CURRENT.set(None if mode=='standard' else (mode,paths))
    try:
        yield
    finally:
        _CURRENT.reset(token)

def configuration():
    return _CURRENT.get()

def admission(rows,guard):
    if len(rows)<8:
        return ['short survey']
    reasons=set()
    previous=rows[0]['page_total']
    for s in rows:
        reasons.update(guard.reasons(s,starting=True,base_page=previous))
        if s['available']<max(guard.commit,math.ceil(.09*s['limit']))+guard.instance+BURST:
            reasons.add('commit margin')
        if s['free']<guard.ram+guard.instance+BURST:reasons.add('physical margin')
        if s['cpu']>55:reasons.add('foreground busy')
        if s['page_total']!=previous:reasons.add('pagefile change')
        if min(s['storage'].values())<guard.data_disk+512:reasons.add('log space')
    values=[s['available']for s in rows]
    if max(values)-min(values)>384:reasons.add('unstable commit')
    return sorted(reasons)

def worker_args(mode,window):
    if mode not in MODES:raise ValueError('未知运行方式')
    if window and mode!='standard':raise ValueError('此性能配置只在无图形隔离副本使用')
    return ['-job-worker-count','1']if mode in ('single','scene-check','scene')else []

def pre_copy():
    """Keep a full reserve on the system drive before preparing a private game copy."""
    import shutil
    from . import sandbox
    if os.name!='nt':raise RuntimeError('本机模式需要 Windows')
    from .guard_windows import Guard,ResourceMeter,M
    g=Guard()
    reserve=0
    for part in sandbox.PARTS:
        source=sandbox.SOURCE/part
        if not source.exists():raise FileNotFoundError(part)
        for f in source.rglob('*') if source.is_dir() else [source]:
            if f.is_file() and not (sandbox.HOME/f.relative_to(sandbox.SOURCE)).is_file():
                reserve+=f.stat().st_size
    required=math.ceil(reserve/M)+512
    destination=sandbox.WORK.resolve().anchor
    floor=g.sys_disk if os.path.splitdrive(destination)[0].casefold()==os.environ['SystemDrive'].casefold() else g.data_disk
    if shutil.disk_usage(destination).free//M<floor+required:
        raise RuntimeError('隔离目录可用空间不足，未开始准备副本')
    meter=ResourceMeter([sandbox.WORK])
    try:
        snapshot=meter.sample(True)
        if snapshot['system_disk']<g.sys_disk or g.reasons(snapshot,starting=True):
            raise RuntimeError('初始资源检查未通过，当前不建立新副本')
    finally:meter.close()


class Watch:
    def __init__(self,settings,game,logs,expected,read_profile):
        from . import sandbox
        if os.name!='nt' or sys.maxsize<2**32:raise RuntimeError('资源保护需要 64 位 Windows')
        from .guard_windows import Guard,EarlyWarning
        self.mode,self.stops=settings
        self.game=Path(game);self.logs=Path(logs).absolute()
        if (self.game!=sandbox.HOME.resolve()or self.game!=self.game.resolve()or
            self.game==sandbox.SOURCE or self.game in sandbox.SOURCE.parents or sandbox.SOURCE in self.game.parents):
            raise RuntimeError('只允许经过隔离检查的游戏副本')
        if self.logs!=self.logs.resolve()or self.logs.is_relative_to(sandbox.SOURCE)or self.logs.is_relative_to(self.game):
            raise RuntimeError('观测目录须独立于原游戏和隔离副本')
        self.sample_file=self.logs/('host-'+uuid.uuid4().hex[:12]+'.jsonl')
        self.guard=Guard();self.early=EarlyWarning()
        self.expected=expected;self.read_profile=read_profile
        self.finish=threading.Event();self.lock=threading.Lock()
        self.failure=None;self.tripped=None;self.base_page=None
        self.job=self.child=self.proc=self.meter=self.writer=self.thread=None
        self.last=None;self.memory=deque();self.closed=False

    def record(self,kind,**fields):
        with self.lock:
            self.writer.write(json.dumps(dict(at=time.time(),kind=kind,**fields),separators=(',',':'),allow_nan=False)+'\n')
            self.writer.flush()

    def check(self):
        if self.failure:raise RuntimeError('本次游戏资源保护停止 '+self.failure)
        if any(k.exists()for k in self.stops):raise RuntimeError('已收到实验停止信号')
        if self.read_profile()!=self.expected:raise RuntimeError('原存档发生变化，已终止本次检查')
        if self.last is not None and time.monotonic()-self.last>2:
            raise RuntimeError('资源观测超时')

    def prepare(self):
        from .guard_windows import ResourceMeter,PrivateJob
        self.check()
        self.writer=self.sample_file.open('x',encoding='utf8')
        self.record('conditions',mode=self.mode,extra=BURST,limits=asdict(self.guard))
        self.meter=ResourceMeter([self.logs,self.game])
        for _ in range(2):
            rows=[]
            for __ in range(8):
                self.check()
                time.sleep(.32)
                rows.append(self.meter.sample(True))
            if self.base_page is None:self.base_page=rows[0]['page_total']
            why=admission(rows,self.guard)
            if rows[0]['page_total']!=self.base_page:why.append('pagefile changed')
            self.record('preflight',samples=rows,denied=why)
            if why:raise RuntimeError('资源不足或短时波动过大，保持暂停 '+', '.join(why))
        self.job=PrivateJob()
        self.check()

    def recheck(self):
        self.check()
        point=self.meter.sample(True)
        why=self.guard.reasons(point,starting=True,base_page=self.base_page)
        if point['page_total']!=self.base_page:why.append('pagefile changed')
        if point['free']<self.guard.instance+self.guard.ram+BURST or point['available']<max(self.guard.commit,math.ceil(.09*point['limit']))+self.guard.instance+BURST:
            why.append('startup reserve')
        if point['cpu']>55:why.append('foreground busy')
        self.record('admission',sample=point,denied=why)
        if why:raise RuntimeError('未获得启动余量 '+', '.join(why))

    def attach(self,child):
        from .guard_windows import psutil
        self.job.attach(child);self.child=child
        self.proc=psutil.Process(child.pid)
        if Path(self.proc.exe()).resolve()!=self.game/'Skul.exe':
            raise RuntimeError('新建进程路径不符')
        self.record('attached',pid=child.pid,workers=worker_args(self.mode,False))
        self.last=time.monotonic()
        self.thread=threading.Thread(target=self.watch,name='private-player-monitor',daemon=True)
        self.thread.start()

    def watch(self):
        from .guard_windows import one,psutil
        pressure=None
        try:
            while not self.finish.wait(.24):
                if self.child.poll()is not None:return
                try:process=one(self.proc,0)
                except psutil.NoSuchProcess:
                    if self.child.poll()is not None:return
                    raise
                process.pop('threads',None)
                sample=self.meter.sample();now=time.monotonic()
                reasons=self.guard.reasons(sample,[process['private']],False,self.base_page)
                signals=self.early.sample(now,sample,self.guard)
                if process['peak_private']>=self.guard.ceiling:signals.append('private peak')
                if now-self.last>2:signals.append('telemetry gap')
                self.memory.append((now,process['private']))
                while len(self.memory)>1 and now-self.memory[1][0]>=300:self.memory.popleft()
                age=now-self.memory[0][0]
                if age>=300:
                    rate=60*(process['private']-self.memory[0][1])/age
                    process['growth_mib_min']=round(rate,3)
                    if rate>self.guard.growth_mib_min and process['private']>.82*self.guard.instance:
                        signals.append('sustained growth')
                self.last=now
                if any(p.exists()for p in self.stops):signals.append('manual stop')
                if self.read_profile()!=self.expected:signals.append('profile changed')
                self.record('sample',state=sample,client=process,pressure=reasons,early=signals)
                actual=[z for z in reasons if z not in ('physical','commit')]
                if sample['free']<self.guard.ram:actual.append('physical')
                if sample['available']<max(self.guard.commit,.09*sample['limit']):actual.append('commit')
                if actual:pressure=pressure if pressure is not None else now
                else:pressure=None
                critical=self.guard.emergency(sample,[process['private']])
                if signals or critical or (pressure is not None and now-pressure>=1):
                    self.failure=', '.join(signals+actual)or'critical resource level'
                    if self.tripped is None:self.tripped=now
                if critical or (self.tripped is not None and now-self.tripped>3.):
                    self.job.close()
                    return
        except BaseException as exc:
            self.failure='monitor '+type(exc).__name__
            # A failed monitor must not leave a game without protection.
            self.job.close()

    def close(self):
        if self.closed:return
        self.closed=True;self.finish.set()
        if self.thread is not None and self.thread.ident is not None:self.thread.join(timeout=3)
        if self.thread is not None and self.thread.is_alive():
            self.failure='monitor timeout'
            self.job.close()
            raise RuntimeError(self.failure)
        if self.job:self.job.close()
        if self.meter:self.meter.close()
        if self.writer:
            try:
                self.record('closed',ended=self.child is None or self.child.poll()is not None,
                            failure=self.failure,profile_ok=self.expected==self.read_profile())
            finally:self.writer.close()
        if self.failure:raise RuntimeError('本次游戏资源保护停止 '+self.failure)
