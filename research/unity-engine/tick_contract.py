"""Portable streaming contract for tick fidelity. Standard library only.

The host adapter supplies typed, source-specific projections. This contract
never assumes one physics tick per decision or interprets hidden engine state.
"""
from __future__ import annotations
from dataclasses import dataclass
from itertools import zip_longest
from typing import Iterable,Mapping,Protocol
import math

class Mismatch(ValueError):pass
@dataclass(frozen=True)
class Tick:
    index:int
    engine:int
    input_at:int
    requested:int
    applied:int
    observed:int
    required:int
    state:Mapping[str,object]
    physics:int|None=None
    seconds:float|None=None
    def check(self,n,last):
        if self.index!=n or (last is not None and self.engine!=last+1):raise Mismatch('missing or repeated tick')
        if self.input_at!=self.engine:raise Mismatch('action bound at a different tick')
        if self.observed<0 or self.required<=0 or self.observed&self.required!=self.required:raise Mismatch('partial input observation')
        if not 0<=self.requested or self.requested&~self.required or self.applied!=self.requested:raise Mismatch('incorrect control delivery')
        if self.physics is not None and (type(self.physics)!=int or self.physics<0):raise Mismatch('invalid physics count')
        if self.seconds is not None and (not math.isfinite(self.seconds)or self.seconds<0):raise Mismatch('invalid simulation duration')
        for name,value in self.state.items():
            if not isinstance(name,str)or not name:raise Mismatch('unnamed projection')
            if isinstance(value,float)and not math.isfinite(value):raise Mismatch('nonfinite field')

class Episode(Protocol):
    # identity should name the owning game, engine, scenario, initial profile,
    # requested seed, and control schema. Exclude the intervention under test.
    identity:tuple[str,...]
    start:Mapping[str,object]
    terminal:str
    def __iter__(self)->Iterable[Tick]:...

def contrast(left:Episode,right:Episode,required:tuple[str,...]):
    if not left.identity or left.identity!=right.identity:raise Mismatch('different starting protocol')
    if not required or len(set(required))!=len(required):raise Mismatch('required domains')
    if not left.terminal or not right.terminal:raise Mismatch('incomplete run')
    initial=sorted(k for k in set(left.start)|set(right.start)if k not in left.start or k not in right.start or left.start[k]!=right.start[k])
    diffs={k:0 for k in required}
    first={};missing={};count=[0,0];fixed=[0,0];logic=[0.,0.];prior=[None,None]
    common=0;unshared=0
    for n,(a,b)in enumerate(zip_longest(left,right)):
        for i,t in enumerate((a,b)):
            if t is None:continue
            t.check(n,prior[i]);prior[i]=t.engine;count[i]+=1
            if t.physics is None:fixed[i]=None
            elif fixed[i]is not None:fixed[i]+=t.physics
            if t.seconds is None:logic[i]=None
            elif logic[i]is not None:logic[i]+=t.seconds
        if a is None or b is None:unshared+=1;continue
        if a.requested!=b.requested or a.required!=b.required:raise Mismatch('different scripts or key spaces')
        common+=1
        for k in required:
            if k not in a.state or k not in b.state:
                missing.setdefault(k,n);continue
            if a.state[k]!=b.state[k]:
                diffs[k]+=1;first.setdefault(k,n)
    if common==0:raise Mismatch('no shared observations')
    same=left.terminal==right.terminal
    return dict(inputs=count,common=common,unshared=unshared,initial_differences=initial,
        missing=missing,first_difference=first,changed=diffs,physics=fixed,logic_seconds=logic,
        terminal_equal=same,matched_declared_projection=not(initial or missing or first or unshared)and same)
