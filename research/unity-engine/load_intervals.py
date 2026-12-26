"""Standard-library validation of a per-update readiness clock prior to accepting input."""
from __future__ import annotations
import math,struct
from statistics import mean

HEADER=struct.Struct('<5i2q')
EVENT=struct.Struct('<4i3q')
def ensure(ok,msg):
    if not ok:raise ValueError(msg)

def parse(stream):
    ensure(len(stream)>=HEADER.size,'short trace')
    version,first,last,count,enabled,hz,wall=HEADER.unpack_from(stream)
    ensure(version==1 and enabled in (0,1)and 0<count<=16384 and last-first in (count,count+1)
           and len(stream)==HEADER.size+count*EVENT.size and hz>0,'coverage')
    previous=wall;native=-1;missing_steps=waits=hold=scaled=0;spans=[];scope=None
    for j,row in enumerate(EVENT.iter_unpack(stream[HEADER.size:])):
        number,missing,loads,frozen,fixed,before,after=row
        ensure(number==first+j+1 and missing in (0,1)and frozen in (0,1)and
               loads>=0 and fixed>=native and after>=before>=previous,'chronology')
        armed=enabled and missing
        if armed:ensure(after-previous>=hz//60,'early release')
        else:ensure(after==before,'out-of-scope sleep')
        flags=(missing,loads,frozen)
        if scope!=flags:
            spans.append(dict(offset=j+1,missing=missing,loads=loads,frozen=frozen,frames=0,wait_ticks=0,elapsed_ticks=0))
            scope=flags
        a=spans[-1];a['frames']+=1;a['wait_ticks']+=after-before;a['elapsed_ticks']+=after-previous
        hold+=after-before;missing_steps+=missing;waits+=int(after>before);scaled+=int(not frozen)
        native=fixed;previous=after
    ensure(sum(s['frames']for s in spans)==count and waits<=missing_steps,'overlap')
    return dict(first=first,last=last,updates=count,restricted=bool(enabled),missing=missing_steps,scaled=scaled,waits=waits,
        waited_s=hold/hz,observation_s=(previous-wall)/hz,frequency=hz,spans=spans)

def grade(rows,pilot):
    arms={'accelerated','reference','hybrid'}
    if pilot:arms.update(('waiting','virtual'))
    ensure(len({r['identity']for r in rows})==len(rows)==2*len(arms),'duplicate')
    values={k:[z for z in rows if z['arm']==k]for k in arms}
    ensure(all(len(z)==2 for z in values.values()),'arms')
    cols=('updates','fixed','seconds','missing','wait','first_trajectory_mismatch')
    means={}
    for k,items in sorted(values.items()):
        for q in items:
            ensure(all(type(q[c])in (int,float)and math.isfinite(q[c])and q[c]>=0 for c in cols) and
                   q['seconds']>0 and q['wait']<=q['seconds'] and q['updates']>0,'measurements')
        means[k]={n:mean(z[n]for z in items)for n in cols}
    ref=means['reference'];candidate=means['hybrid'];base=means['accelerated']
    def ratios(key):
        return dict(hybrid_to_reference=candidate[key]/ref[key]if ref[key]else None,
                    hybrid_to_prior=candidate[key]/base[key]if base[key]else None)
    all_ok=all(r['complete']is True and r['profile']is True and r['safe']is True for r in rows)
    engaged=all(v['wait']>0 and v['virtual_reads']>0 for v in values['hybrid'])
    close_updates=abs(candidate['updates']-ref['updates'])<=max(3,.25*ref['updates'])
    close_fixed=abs(candidate['fixed']-ref['fixed'])<=max(2,.1*ref['fixed'])
    speed=candidate['seconds']<=1.05*base['seconds'] and candidate['seconds']<=.9*ref['seconds']
    original=all(0<v['updates']/v['seconds']<=62 and v['wait']>0 for v in values['reference'])
    return dict(means=means,ratios={k:ratios(k)for k in ('seconds','fixed','updates')},engaged=engaged,reference=original,
       all_ok=all_ok,close_updates=close_updates,close_fixed=close_fixed,elapsed_test=speed,
       qualified=bool(all_ok and original and engaged and close_updates and close_fixed and speed))
