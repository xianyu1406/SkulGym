"""Resource-probe A/B. Never substitute a cached value for safety signals."""
from engine_run import *
from resources import one
def audit(label):
    e=envroot('SKUL_EVIDENCE');p=psutil.Process()
    blocks=[];v=p.num_threads();start=time.perf_counter()
    for use in [False,True,True,False,True,False,False,True]:
        times=[];cpu=time.thread_time()
        for i in range(8):
            at=time.perf_counter_ns();m=one(p,v if use else None);times.append((time.perf_counter_ns()-at)/1000)
            must(m['private']>0 and m['rss']>0 and m['pid']==p.pid and m['peak_private']>=m['private'],'guard')
        blocks.append(dict(cached_diagnostic=use,cpu=time.thread_time()-cpu,samples=times))
    stats={str(k):summary([x for q in blocks if q['cached_diagnostic']==k for x in q['samples']])for k in [False,True]}
    out=e/'核验'/slug(label);out.mkdir()
    save(out/'self.json',dict(elapsed=time.perf_counter()-start,units='microseconds',code=sha(Path(__file__)),resource=sha(here/'resources.py'),
           samples=blocks,estimates=stats))
    print('PASS diagnostic timing median us',[round(v['median'],2)for v in stats.values()])
if __name__=='__main__':audit(sys.argv[1])
