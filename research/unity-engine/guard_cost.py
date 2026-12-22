"""Isolate monitoring cost on the supervisor itself. No interrupts, settings or game."""
from engine_run import *
from capacity import lane_memory
from resources import ResourceMeter,one
def profile(tag):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');sys.path.insert(0,str(d/'stage9b'))
    from pilot import client
    start=time.perf_counter();cpu=time.process_time()
    p=psutil.Process()
    meter=ResourceMeter([d,e])
    def unrelated():
        return any((v.info['name']or'').casefold()=='skul.exe'for v in psutil.process_iter(['name']))
    def disks():
        return [shutil.disk_usage(z).free for z in ('C:/',d,e)]
    def check():return [(x/'STOP').exists()for x in [d,e]]
    def identity():
        psutil.process_iter.cache_clear()
        return unrelated()
    try:
        tests=[('memory_info',p.memory_info,24),('cpu_times',p.cpu_times,24),('thread_count',p.num_threads,16),
             ('memory_full',lambda:lane_memory(p),6),('one',lambda:one(p),24),
             ('full_profile_hash',client.profile_hashes,48),('stop',check,32),('other_game',unrelated,8),
             ('disk',disks,10),('host_cpu',psutil.cpu_percent,12),('gpu',meter.gpu.sample,5),
             ('system',meter.os.snapshot,20),('cached',meter.sample,20),('fresh',lambda:meter.sample(True),8)]
        timings={}
        for name,target,n in tests:
            target();x=[];limit=time.perf_counter()+2.5;t=time.thread_time()
            for i in range(n):
                a=time.perf_counter_ns();target();x.append((time.perf_counter_ns()-a)/1e6)
                if time.perf_counter()>limit:break
            thread=(time.thread_time()-t)*1000
            timings[name]=dict(wall_ms=summary(x),total_cpu_ms=thread)
            print(name,len(x),round(statistics.median(x),4),round(thread/max(1,len(x)),4))
    finally:meter.close()
    out=e/'核验'/slug(tag);out.mkdir()
    save(out/'supervisor.json',dict(wall=time.perf_counter()-start,cpu=time.process_time()-cpu,breakdown=timings,code=sha(Path(__file__)),system='self'))
    print('PASS cost',tag)
if __name__=='__main__':profile(sys.argv[1])
