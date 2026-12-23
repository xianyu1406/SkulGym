"""Independent checks for persistent game adapters. Uses the standard library only.

Callers must supply real observations of the input system. The clear rule here is
only for a binding that resets history to the newly committed value. Other native
semantics require a different rule. No absent history is inferred from proximity.
"""
from __future__ import annotations
from dataclasses import dataclass,asdict
from collections import Counter
from typing import Iterable
import math

def _finite(*values):
    if not all(type(v) in (int,float)and math.isfinite(v)for v in values):
        raise ValueError('finite clock readings required')

@dataclass(frozen=True)
class Window:
    raw_start:float
    raw_end:float
    local_start:float
    local_end:float
    def __post_init__(self):
        _finite(*asdict(self).values())
        if self.raw_end<self.raw_start or self.local_end<self.local_start:
            raise ValueError('clock moved backwards within an interval')
    def continuation(self,next_raw_start:float)->float:
        _finite(next_raw_start)
        if next_raw_start<self.raw_end:raise ValueError('source changed or rolled back')
        return self.local_end+(next_raw_start-self.raw_end)

def boundaries(windows:Iterable[Window],tolerance=0.):
    """Check a virtual timer that is supposed to follow native time during reset."""
    _finite(tolerance)
    if tolerance<0:raise ValueError('negative tolerance')
    prev=None
    for i,v in enumerate(windows):
        if prev is not None:
            expected=prev.continuation(v.raw_start)
            error=v.local_start-expected
            yield dict(index=i,gap=v.local_start-prev.local_end,expected=expected,error=error,
                       backwards=v.local_start<prev.local_end,continuous=abs(error)<=tolerance and v.local_start>=prev.local_end)
        prev=v

@dataclass(frozen=True)
class Buttons:
    index:int
    desired:int
    held:int
    down:int
    up:int
    sampled:int
    duplicate:int=0
    cleared:int|None=None
    before:int|None=None
    last:int|None=None

def audit_buttons(source:Iterable[Buttons],required:int,initial:int):
    """Preserve both the adjacent-mask and directly observed key-history tests."""
    def valid(x):return type(x)is int and x>=0 and not(x&~required)
    if type(required)is not int or required<1 or not valid(initial):raise ValueError('unknown control space')
    previous=initial;counts=Counter();first={};total=0
    for i,item in enumerate(source):
        if type(item.index)is not int or item.index!=i:raise ValueError('missing or repeated row')
        for k,q in asdict(item).items():
            if k=='index'or(q is None and k in ('cleared','before','last')):continue
            if not valid(q):raise ValueError('invalid button state '+k)
        total+=1
        def mark(kind):
            counts[kind]+=1
            first.setdefault(kind,i)
        key=item.held
        invalid=item.sampled!=required or item.duplicate!=0 or key!=item.desired or bool(item.down&item.up)
        if invalid:mark('delivery')
        adjacent=item.down==(key&~previous)and item.up==(previous&~key)
        if not adjacent:mark('raw_edge')
        if item.cleared is None or item.before is None or item.last is None:
            mark('unknown_history')
        else:
            old=(previous&~item.cleared)|(key&item.cleared)
            if item.cleared:mark('observed_clear')
            valid_history=(item.before==(previous&~item.cleared)and item.last==old and
                        item.down==(key&~old)and item.up==(old&~key))
            if not valid_history:mark('history_conflict')
            if not adjacent and valid_history and not invalid:mark('explained_by_clear')
        previous=key
    if not total:raise ValueError('empty trace')
    return dict(n=total,counts=dict(counts),first=first,adjacent_ok=not(counts['delivery']or counts['raw_edge']),
            native_history_ok=not(counts['delivery']or counts['unknown_history']or counts['history_conflict']))
