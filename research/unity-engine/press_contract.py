"""Portable audit of observed double presses at exact time boundaries.
No time reconstruction replaces measurements. Audit one monotone input stream at a time.
"""
from __future__ import annotations
from dataclasses import dataclass
from collections import Counter
import math,struct
from typing import Iterable

@dataclass(frozen=True)
class Press:
    tick:int
    key:int
    time:float|None
    twice:bool|None
    reset:bool=False

def single(value):
    try:x=struct.unpack('<f',struct.pack('<f',float(value)))[0]
    except (OverflowError,ValueError,struct.error)as error:raise ValueError('invalid single')from error
    if not math.isfinite(x):raise ValueError('invalid single')
    return x

def finite(v):
    if type(v)not in (float,int)or not math.isfinite(v):raise ValueError('finite number required')
    return float(v)

def alternative_times(origin,tick,frequency):
    """Sensitivity for a constant-frequency clock with a binary32 initial reading."""
    if type(tick)is not int or not 0<=tick<=2**31-1:raise ValueError('tick')
    rate=finite(frequency);origin=finite(origin)
    if rate<=0 or single(rate)<=0 or single(origin)!=origin:raise ValueError('clock specification')
    return (single(origin+single(single(tick)/single(rate))),single(origin+tick/rate))

def audit(events:Iterable[Press],*,threshold,precision,inclusive,origin=None,frequency=None):
    """Observe actual pairs in input order. Clock models are optional diagnostics.
    A missing time breaks both adjacent measured intervals. A reset drops the predecessor.
    A backwards time is reported and excluded from the normal flag test.
    """
    if precision not in ('binary32','binary64')or type(inclusive)is not bool:raise ValueError('comparison')
    threshold=finite(threshold)
    if threshold<=0:raise ValueError('threshold')
    cast=single if precision=='binary32'else float
    if not math.isfinite(cast(threshold))or cast(threshold)<=0:raise ValueError('threshold precision')
    threshold=cast(threshold)
    models=origin is not None or frequency is not None
    if models:
        if precision!='binary32':raise ValueError('arithmetic models are for binary32 only')
        alternative_times(origin,0,frequency)
    def flag(delta):return delta<=threshold if inclusive else delta<threshold
    seen={};previous=-1;totals=Counter();diagnosis=Counter()
    for event in events:
        if not isinstance(event,Press):raise ValueError('press record')
        i=event.tick;k=event.key;x=event.time;y=event.twice
        if type(i)is not int or not 0<=i<=2**31-1 or i<previous:raise ValueError('chronology')
        if type(k)is not int or k<0 or type(event.reset)is not bool or (y is not None and type(y)is not bool):raise ValueError('key or flag')
        prior=seen.get(k)
        if prior and prior[0]==i:raise ValueError('duplicate key at this tick')
        previous=i;totals['events']+=1
        if x is not None:
            x=finite(x)
            if x!=cast(x):raise ValueError('recorded precision does not match contract')
        else:totals['missing_timestamps']+=1
        if y is None:totals['missing_flags']+=1
        stamps=alternative_times(origin,i,frequency)if models else None
        keys=('step_first','round_end')
        if models and x is not None:
            diagnosis['timestamps_tested']+=1
            for name,z in zip(keys,stamps,strict=True):diagnosis[name+'_timestamp']+=int(x!=z)
        seen[k]=(i,x,stamps)
        if event.reset:
            totals['history_clears']+=1;prior=None
        if prior is None:
            totals['unpaired']+=1;continue
        totals['pairs']+=1
        if x is None or prior[1]is None:
            totals['unknown_interval']+=1;continue
        elapsed=cast(x-prior[1])
        if not math.isfinite(elapsed):raise ValueError('elapsed')
        if elapsed<0:
            totals['backwards']+=1
            if y:totals['backwards_flagged']+=1
            continue
        totals['measured_intervals']+=1
        if elapsed==threshold:totals['exact_boundary']+=1
        if y is None:
            totals['unlabelled_interval']+=1;continue
        totals['classified']+=1
        totals['flag_mismatch']+=int(y!=flag(elapsed))
        if models:
            predictions=[flag(single(t-u))for t,u in zip(stamps,prior[2],strict=True)]
            diagnosis['distinct_predictions']+=int(predictions[0]!=predictions[1])
            for name,z in zip(keys,predictions,strict=True):diagnosis[name+'_flag']+=int(y!=z)
    if not totals['events']:raise ValueError('no observations')
    return dict(counts=dict(totals),sensitivity=dict(diagnosis)if models else None,
       tested=totals['classified']>0,complete=bool(totals['pairs']>0 and totals['classified']==totals['pairs']))
