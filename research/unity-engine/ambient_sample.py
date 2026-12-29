"""Read-only, process-scoped PDH sampling. Never change power, affinity or scheduling."""
from __future__ import annotations

import ctypes as c
import json
import math
import os
from pathlib import Path
import statistics as stats
import threading
import time

NAMES = ("performance", "busy")
LABELS = ("% Processor Performance", "% Processor Time")
DOUBLE_RAW_RANGE = 0x00000200 | 0x00008000   # PDH_FMT_DOUBLE | PDH_FMT_NOCAP100


class Value(c.Structure):
    _fields_ = [("status",c.c_uint32),("value",c.c_double)]


class Power(c.Structure):
    _fields_ = [("ac",c.c_ubyte),("flags",c.c_ubyte),("level",c.c_ubyte),("saving",c.c_ubyte),
                ("remaining",c.c_uint32),("capacity",c.c_uint32)]


def require(ok, why):
    if not ok:
        raise ValueError(why)


def check(value, why):
    if value != 0:
        raise OSError(why+" 0x%08x"%value)


def reported(status, data, number):
    return float(number) if not status and data in (0,1) and math.isfinite(number) else None


def power_values(raw):
    return dict(ac=int(raw.ac) if raw.ac in (0,1) else None,
                level=int(raw.level) if raw.level<=100 else None,
                saver=int(raw.saving) if raw.saving in (0,1) else None)


class Probe:
    def __init__(self,cpus):
        require(os.name=="nt" and 0<len(cpus)<=64 and len(set(cpus))==len(cpus)
                and all(0<=i<64 for i in cpus),"supported group")
        require(c.sizeof(Value)==16 and c.sizeof(Power)==12,"counter packing")
        lib=c.WinDLL("pdh.dll",use_last_error=True)
        kernel=c.WinDLL("kernel32.dll",use_last_error=True)
        handle=c.c_void_p
        word=c.c_uint32
        index=c.c_size_t
        def api(lib,fn,ret,*args):
            function=getattr(lib,fn)
            function.argtypes=list(args)
            function.restype=ret
            return function
        create=api(lib,"PdhOpenQueryW",word,c.c_wchar_p,index,c.POINTER(handle))
        append=api(lib,"PdhAddEnglishCounterW",word,handle,c.c_wchar_p,index,c.POINTER(handle))
        self.read=api(lib,"PdhCollectQueryData",word,handle)
        self.close=api(lib,"PdhCloseQuery",word,handle)
        self.measure=api(lib,"PdhGetFormattedCounterValue",word,handle,word,c.POINTER(word),c.POINTER(Value))
        self.power=api(kernel,"GetSystemPowerStatus",c.c_int,c.POINTER(Power))
        self.query=handle()
        self.entries=[]
        self.absent=[]
        self.keys=["_Total"]+["0,%d"%k for k in cpus]
        check(create(None,0,c.byref(self.query)),"counter set")
        try:
            for i,name in enumerate(self.keys):
                for k,metric in zip(NAMES,LABELS,strict=True):
                    target=handle()
                    path="\\Processor Information("+name+")\\"+metric
                    state=append(self.query,path,0,c.byref(target))
                    if not state:
                        self.entries.append((i,k,target))
                    else:
                        self.absent.append(dict(core=i,parameter=k,code=int(state)))
            require(self.entries,"no counters")
            check(self.read(self.query),"warmup")
        except BaseException:
            self.stop()
            raise

    def stop(self):
        if self.query:
            v=self.query
            self.query=None
            check(self.close(v),"release query")

    def sample(self):
        begin=time.perf_counter()
        absolute=time.time()
        cpu=time.thread_time()
        data={k:[None]*len(self.keys) for k in NAMES}
        code=self.read(self.query)
        failures=[]
        if not code:
            for i,key,value in self.entries:
                result=Value()
                ok=self.measure(value,DOUBLE_RAW_RANGE,None,c.byref(result))
                num=reported(ok,result.status,result.value)
                if num is None:
                    failures.append([i,key,int(ok),int(result.status)])
                data[key][i]=num
        raw=Power()
        source=power_values(raw) if self.power(c.byref(raw)) else None
        return dict(kind="reading",at=absolute,monotone=begin,code=int(code),errors=failures,
                    power=source,clock=time.perf_counter()-begin,thread=time.thread_time()-cpu,**data)


class Worker:
    def __init__(self, path, cpus, interval=1., limit=1800):
        self.path=Path(path)
        self.list=list(cpus)
        require(interval>=1 and 1<=limit<=7200,"bounded observer")
        self.until=limit
        self.interval=interval
        self.ready=threading.Event()
        self.finished=threading.Event()
        self.problem=None
        self.reader=threading.Thread(target=self._record,name="workload-sampling",daemon=True)

    def _record(self):
        began=time.perf_counter()
        start=time.thread_time()
        try:
            with self.path.open("x",encoding="utf8",newline="\n") as logs:
                def save(msg):
                    logs.write(json.dumps(msg,separators=(",",":"),sort_keys=True,allow_nan=False)+"\n")
                    logs.flush()
                meter=Probe(self.list)
                n=0
                try:
                    origin=time.perf_counter()
                    setup_cpu=time.thread_time()-start
                    save(dict(kind="opened",issued=time.time(),cpus=self.list,labels=meter.keys,interval=self.interval,
                              missing=meter.absent,setup=origin-began,setup_cpu=setup_cpu))
                    self.ready.set()
                    deadline=origin
                    for _ in range(self.until):
                        deadline+=self.interval
                        if self.finished.wait(max(0.,deadline-time.perf_counter())):
                            break
                        result=meter.sample()
                        result["sequence"]=n
                        result["lag"]=result["monotone"]-deadline
                        save(result)
                        n+=1
                        deadline=max(deadline,time.perf_counter()-.02)
                finally:
                    meter.stop()
                save(dict(kind="closed",count=n,at=time.time(),seconds=time.perf_counter()-began,
                          cpu=time.thread_time()-start,requested=self.finished.is_set()))
        except Exception as error:
            self.problem=repr(error)[:250]
        finally:
            self.ready.set()

    def begin(self):
        self.reader.start()
        require(self.ready.wait(15) and not self.problem,"open failed "+str(self.problem))
        return self

    def end(self):
        self.finished.set()
        self.reader.join(15)
        require(not self.reader.is_alive() and not self.problem,"recording failure "+str(self.problem))


def account(path):
    records=[json.loads(line)for line in Path(path).read_bytes().splitlines()]
    first,last=records[0],records[-1];middle=records[1:-1]
    require(first["kind"]=="opened" and last["kind"]=="closed" and len(middle)==last["count"] and middle,"lifecycle")
    for i,row in enumerate(middle):
        require(row["kind"]=="reading" and row["sequence"]==i and
                all(len(row[k])==len(first["labels"]) for k in NAMES),"identity")
        if i:
            require(row["monotone"]>middle[i-1]["monotone"] and row["at"]>middle[i-1]["at"],"clock")
    gaps=[b["monotone"]-a["monotone"] for a,b in zip(middle,middle[1:])]
    perf=[v for r in middle for v in r["performance"] if v is not None]
    return dict(n=len(middle),setup=first["setup"],seconds=last["seconds"],cpu=last["cpu"],
                cpu_ms_per_second=1000*last["cpu"]/last["seconds"],
                setup_cpu=first["setup_cpu"],steady_ms_per_second=1000*(last["cpu"]-first["setup_cpu"])/(last["seconds"]-first["setup"]),
                median_ms=1000*stats.median(r["clock"]for r in middle),peak_ms=1000*max(r["clock"]for r in middle),
                longest=max(gaps,default=None),missing=len(first["missing"]),
                issue_codes=sum(len(r["errors"])+bool(r["code"])for r in middle),
                missing_values=sum(v is None for r in middle for k in NAMES for v in r[k]),
                perf_min=min(perf,default=None),perf_max=max(perf,default=None),
                total_power=[dict(zip(("ac","level","saver"),v))for v in
                             sorted({(s.get("ac"),s.get("level"),s.get("saver")) for s in (q["power"]or{}for q in middle)},key=str)])


def trial(path, cores, count):
    worker=Worker(path,cores,limit=count).begin()
    worker.reader.join(15+2*count)
    worker.end()
    return account(path)
