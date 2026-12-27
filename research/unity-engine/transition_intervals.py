"""Read actual frame deltas as used. Do not turn duplicate observations into elapsed seconds."""
import math
import struct
from collections import defaultdict
from statistics import median

def check(ok,reason):
    if not ok:raise ValueError(reason)
def records(data):
    check(len(data)>=36 and (len(data)-36)%12==0,'length')
    check(struct.unpack_from('<8i',data)==(1,)*8 and struct.unpack_from('<i',data,len(data)-4)[0]==(len(data)-36)//12,'receipts')
    rows=list(struct.iter_unpack('<2if',data[32:-4]))
    check(all(0<=k<8 and math.isfinite(x)and x>=0 for f,k,x in rows),'invalid reads')
    check(all(a[0]<=b[0]for a,b in zip(rows,rows[1:])),'frame order')
    return rows
def summarize(rows,frame,clock,frozen):
    n=len(frozen);check(n>0 and len(clock)==n+1 and all(u<v for u,v in zip(clock,clock[1:])),'times')
    by=defaultdict(dict);merged={};counts=[0]*8;outside=0;repeat=0;spans=[]
    for f,k,d in rows:
        i=f-frame
        if i<0 or i>=n:outside+=1;continue
        check(0<=k<8,'reader')
        if i in by[k]:repeat+=1
        check(merged.setdefault(i,d)==d,'inconsistent within frame')
        by[k][i]=d;counts[k]+=1
    for kind,s in by.items():
        ids=sorted(s);starts=[0]+[i for i in range(1,len(ids))if ids[i]!=ids[i-1]+1]+[len(ids)]
        for a,b in zip(starts,starts[1:]):
            cells=ids[a:b];first=cells[0];last=cells[-1]
            # unscaledDeltaTime reports the interval leading to the current frame.
            complete=first>0 and last<n-1
            logical=len(cells)/60.;delta=math.fsum(s[k]for k in cells)
            wall=float(clock[last]-clock[first-1]) if complete else None
            current=float(clock[last+1]-clock[first])
            spans.append(dict(kind=kind,first=first,last=last,frames=len(cells),complete=complete,
                 target=logical,observed=delta,prior_s=wall,current_s=current,paused=sum(bool(frozen[i])for i in cells),
                 long=complete and len(cells)>=20))
    eligible=[v for v in spans if v['long']]
    return dict(rows=len(rows),counts=counts,covered=len(merged),discarded=outside,within_function_repeat=repeat,
        simultaneous=sum(map(len,by.values()))-len(merged),paused=sum(bool(x)for x in frozen),
        frozen_covered=sum(bool(frozen[j])for j in merged),spans=spans,long_spans=len(eligible),
        summed_unique=math.fsum(merged.values()),long_median={
           key:median(v['observed']/v[key]for v in eligible) if eligible else None for key in ('target','prior_s','current_s')},
        median_delta=median(merged.values())if merged else None)
