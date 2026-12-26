# Windows telemetry primitives from SkulGym research/unity-engine at a7cc1c0e9cf54a675a768a9380cc7af714ed9400.
# The offline scripts are excluded from the in-process runtime.
"""Read-only Windows telemetry and finite, conservative admission.

The monitor never changes system settings or terminates by process name.
A private job object owns only the child it was assigned. Counters are MiB.
"""
import ctypes as C
from ctypes import wintypes as T
from dataclasses import dataclass,asdict
import os,shutil,sys,time,psutil,threading,math,json
from pathlib import Path
from collections import deque
M=1024**2
U=C.c_size_t
class Performance(C.Structure):
    _fields_=[('cb',T.DWORD)]+[(s,U) for s in 'committed limit peak physical free cache kernel paged nonpaged page'.split()]+[(s,T.DWORD) for s in ('handles','processes','threads')]
class Pages(C.Structure):
    _fields_=[('cb',T.DWORD),('reserved',T.DWORD),('total',U),('used',U),('peak',U)]
class System:
    def __init__(self):
        self.api=C.WinDLL('kernel32.dll',use_last_error=True)
        self.psapi=C.WinDLL('psapi.dll',use_last_error=True)
        self.read=self.api.K32GetPerformanceInfo
        self.read.argtypes=[C.POINTER(Performance),T.DWORD];self.read.restype=T.BOOL
        self.cb=C.WINFUNCTYPE(T.BOOL,C.c_void_p,C.POINTER(Pages),T.LPCWSTR)
        self.enum=self.psapi.EnumPageFilesW;self.enum.argtypes=[self.cb,C.c_void_p];self.enum.restype=T.BOOL
    def snapshot(self):
        p=Performance();p.cb=C.sizeof(p)
        if not self.read(C.byref(p),p.cb):raise C.WinError(C.get_last_error())
        unit=p.page/M
        a={name:int(getattr(p,name)*unit) for name in ('committed','limit','peak','physical','free')}
        a['available']=int((p.limit-p.committed)*unit)
        if not (4096<=p.page<=65536 and 0<p.committed<p.limit and 0<=p.free<=p.physical):raise ValueError('invalid memory counters')
        entries=[]
        @self.cb
        def record(ctx,info,name):
            r=info.contents;entries.append((int(r.total*unit),int(r.used*unit),int(r.peak*unit)));return True
        if not self.enum(record,None)or not entries:raise RuntimeError('cannot measure page file')
        a['page_total'],a['page_used'],a['page_peak']=map(sum,zip(*entries))
        return a

class GpuMem(C.Structure):
    _fields_=[('total',C.c_uint64),('free',C.c_uint64),('used',C.c_uint64)]
class GpuUsage(C.Structure):
    _fields_=[('gpu',C.c_uint),('memory',C.c_uint)]
class NV:
    """NVIDIA board-wide resident usage. Does not attribute other apps to this task."""
    def __init__(self):
        self.lib=C.WinDLL(str(Path(os.environ['WINDIR'])/'System32/nvml.dll'))
        if self.lib.nvmlInit_v2():raise RuntimeError('NVML init')
        self.device=C.c_void_p()
        if self.lib.nvmlDeviceGetHandleByIndex_v2(0,C.byref(self.device)):raise RuntimeError('NVML device')
    def sample(self):
        a=GpuMem();u=GpuUsage()
        if self.lib.nvmlDeviceGetMemoryInfo(self.device,C.byref(a)):raise RuntimeError('NVML total')
        ok=self.lib.nvmlDeviceGetUtilizationRates(self.device,C.byref(u))==0
        return dict(gpu_total=int(a.total/M),gpu_used=int(a.used/M),gpu_free=int(a.free/M),gpu_load=int(u.gpu)if ok else None)
    def close(self):
        self.lib.nvmlShutdown()

class Limits(C.Structure):
    _fields_=[('per_process',C.c_int64),('per_job',C.c_int64),('flags',T.DWORD),('minimum',U),('maximum',U),
             ('count',T.DWORD),('affinity',U),('priority',T.DWORD),('scheduling',T.DWORD)]
class Extended(C.Structure):
    _fields_=[('basic',Limits),('io',C.c_uint64*6),('process',U),('job',U),('peak_process',U),('peak_job',U)]
class PrivateJob:
    def __init__(self):
        self.lib=C.WinDLL('kernel32.dll',use_last_error=True)
        create=self.lib.CreateJobObjectW;create.argtypes=[C.c_void_p,T.LPCWSTR];create.restype=T.HANDLE
        h=create(None,None)
        if not h:raise C.WinError(C.get_last_error())
        self.h=T.HANDLE(h)
        value=Extended();value.basic.flags=0x2000 # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.lib.SetInformationJobObject(self.h,9,C.byref(value),C.sizeof(value)):
            e=C.get_last_error();self.close();raise C.WinError(e)
    def attach(self,child):
        if not self.lib.AssignProcessToJobObject(self.h,T.HANDLE(int(child._handle))):raise C.WinError(C.get_last_error())
    def close(self):
        if self.h:self.lib.CloseHandle(self.h);self.h=None

@dataclass(frozen=True)
class Guard:
    sys_disk:int=12288
    data_disk:int=6144
    ram:int=6144
    commit:int=4352
    gpu:int=1536
    device_start:int=256
    instance:int=2048
    ceiling:int=2304
    increased_page:int=32
    growth_mib_min:float=35.
    def reasons(self,s,peers=(),starting=False,base_page=None):
        reasons=[]
        # Treat unobserved increments to the expected in-flight peak as committed.
        reserve=sum(max(0,self.instance-v) for v in peers)
        need=reserve+(self.instance if starting else 0)
        if s['free']<self.ram+need:reasons.append('physical')
        if s['available']<max(self.commit,math.ceil(.09*s['limit']))+need:reasons.append('commit')
        if s['system_disk']<self.sys_disk:reasons.append('system_disk')
        if min(s['storage'].values())<self.data_disk:reasons.append('storage')
        if s['gpu_free']<self.gpu+(self.device_start if starting else 0):reasons.append('vram')
        if any(v>self.ceiling for v in peers):reasons.append('private')
        if base_page is not None and s['page_total']>base_page+self.increased_page:reasons.append('pagefile_grew')
        if starting and s.get('cpu',0)>84:reasons.append('cpu_busy')
        return reasons
    def emergency(self,s,peers):
        return (s['free']<4096 or s['available']<3072 or s['system_disk']<10240 or min(s['storage'].values())<2048
                or any(v>self.ceiling+128 for v in peers) or s['gpu_free']<512)

def one(p,cached_threads=None):
    m=p.memory_info();t=p.cpu_times()
    return dict(pid=p.pid,private=round(m.private/M,2),rss=round(m.rss/M,2),peak_rss=round(m.peak_wset/M,2),
                peak_private=round(m.peak_pagefile/M,2),cpu=round(t.user+t.system,6),threads=p.num_threads()if cached_threads is None else cached_threads)

class ResourceMeter:
    def __init__(self,drives):
        self.os=System();self.gpu=NV();self.drives=set(str(Path(s).resolve().anchor) for s in drives)
        self.sysdrive=os.environ['SystemDrive']+os.sep
        self.sample_cache=None;self.last=0
        psutil.cpu_percent()
    def sample(self,force=False):
        now=time.perf_counter();s=self.os.snapshot()
        if force or now-self.last>.8:
            self.sample_cache=dict(system_disk=shutil.disk_usage(self.sysdrive).free//M,storage={k[:1]:shutil.disk_usage(k).free//M for k in sorted(self.drives)},
                                  cpu=psutil.cpu_percent(),**self.gpu.sample());self.last=now
        return dict(at=round(time.time(),4),**s,**self.sample_cache)
    def close(self):self.gpu.close()


class EarlyWarning:
    def __init__(self):
        self.recent=deque()
        self.high_load=None
    def sample(self,now,row,guard):
        history=self.recent
        if history and now<history[-1][0]:
            history.clear();self.high_load=None
        while history and now-history[0][0]>3.:history.popleft()
        values=(row['available'],row['free'],row['system_disk'])
        history.append((now,values))
        high=[max(r[1][i] for r in history)for i in range(3)]
        losses=[max(0,a-b)for a,b in zip(high,values)]
        reasons=[]
        if losses[0]>=1024 and values[0]<max(guard.commit,.09*row['limit'])+1024:reasons.append('commit_burst')
        if losses[1]>=1536 and values[1]<guard.ram+1536:reasons.append('ram_burst')
        if losses[2]>=512 and values[2]<guard.sys_disk+2048:reasons.append('storage_burst')
        if row['cpu']>=90.:
            if self.high_load is None:self.high_load=now
            if now-self.high_load>=12:reasons.append('sustained_high_system_cpu')
        else:self.high_load=None
        return reasons
