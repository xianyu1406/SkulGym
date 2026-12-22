"""Conservative cold-cohort and per-lane admission. No system mutations."""
from __future__ import annotations
import math,os,statistics,time
from pathlib import Path
from resources import Guard,ResourceMeter
def needed_disk(frames,batch,repeats,slots,witness=False,emit=False):
    # Ordinary per-tick instrumentation ~650 B, plus compressed state/logs,
    # receipts and end-of-step journals. Use a conservative envelope, retain
    # a second hard limit via live readings, and never delete prior evidence.
    payload=frames*(8192+(65536 if witness else 0))
    if emit:payload+=math.ceil(frames/max(1,batch))*262144
    return slots*(128+math.ceil(repeats*payload/(1024**2)))

def ceiling(guard,s,max_slots=8,saving=0,evidence=None):
    if not isinstance(max_slots,int)or not 1<=max_slots<=8:raise ValueError('cohort range')
    counts={}
    for n in range(1,max_slots+1):
        # n-1 placeholders reserve the remaining launches before opening lane 1.
        reasons=guard.reasons(s,[0]*(n-1),True,s['page_total'])
        if s['gpu_free']<guard.gpu+guard.device_start*n and 'vram' not in reasons:reasons.append('vram')
        if evidence is not None:
            disk=s['storage'].get(evidence,0)
            if disk<guard.data_disk+saving*n:reasons.append('logging')
        if s.get('cpu',0)>70 and n>1:reasons.append('busy cohort')
        counts[n]=reasons
    return {'max_safe':max([n for n in counts if not counts[n]]or[0]),'by_slots':counts}

def survey(work,data,samples=4,delay=.35,limit=None):
    meter=ResourceMeter([work,data]);guard=limit or Guard()
    try:
        points=[]
        for _ in range(samples):
            time.sleep(delay);s=meter.sample(True)
            points.append({'facts':s,**ceiling(guard,s)})
        n=min(t['max_safe']for t in points)
        if len({r['facts']['page_total']for r in points})!=1:n=0
        return dict(ceiling=n,readings=points)
    finally:meter.close()

if __name__=='__main__':
    import json
    print(json.dumps(survey(Path(os.environ['SKUL_LAB']),Path(os.environ['SKUL_EVIDENCE'])),ensure_ascii=False))

def lane_memory(proc):
    """Snapshot the Windows private working set (USS) separately from private commit."""
    from resources import M
    info=proc.memory_full_info()
    return dict(resident=round(info.rss/M,3),uss=round(info.uss/M,3),shareable=round((info.rss-info.uss)/M,3))
