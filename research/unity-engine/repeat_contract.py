"""Timing contract for an input library that repeats a held key on a deadline.
Portable, standard-library only. Only for input systems that rearm on the
observed event time. Unsupported initial holds remain unknown until reset.
"""
from __future__ import annotations
from dataclasses import dataclass
from press_contract import single,finite

@dataclass(frozen=True)
class RepeatResult:
    deadline_mask:int
    predicted:int
    unknown:int
    equal:int
    discrepancy:int

class HeldClock:
    def __init__(self,*,keys,first,interval,precision,inclusive):
        if type(keys)is not int or not 1<=keys<=128:raise ValueError('keys')
        if type(inclusive)is not bool or precision not in ('binary32','binary64'):raise ValueError('timing')
        self.all=(1<<keys)-1
        self.cast=single if precision=='binary32'else float
        self.first=self.cast(finite(first));self.every=self.cast(finite(interval))
        if self.first<=0 or self.every<=0:raise ValueError('durations')
        self.inclusive=inclusive
        self.deadlines={};self.previous_time=None;self.previous=None
    def _advance(self,now,delay):
        value=self.cast(now+delay)
        if value<=now:raise ValueError('deadline not representable')
        return finite(value)
    def step(self,now,previous,held,observed):
        """Previous is the actual pre-commit state, after any input clear."""
        now=finite(now)
        if now!=self.cast(now)or now<0 or (self.previous_time is not None and now<self.previous_time):
            raise ValueError('time or precision')
        for v in (previous,held,observed):
            if type(v)is not int or not 0<=v<=self.all:raise ValueError('mask')
        if self.previous is not None and previous&~self.previous:raise ValueError('missing input transition')
        known=fired=unknown=equal=0
        remove=(self.previous or 0)&~held
        while remove:
            k=remove&-remove;remove^=k
            self.deadlines.pop(k,None)
        bits=held
        while bits:
            k=bits&-bits;bits^=k
            if not previous&k:
                self.deadlines[k]=self._advance(now,self.first)
            elif k in self.deadlines:
                deadline=self.deadlines[k]
                if now==deadline:equal|=k
                if now>deadline or (self.inclusive and now==deadline):
                    fired|=k
                    self.deadlines[k]=self._advance(now,self.every)
            else:unknown|=k;continue
            known|=k
        self.previous=held;self.previous_time=now
        return RepeatResult(known,fired,unknown,equal,(fired^observed)&~unknown)

def uniform_clock(origin,tick,frequency,kind):
    """Two explicit binary32 arithmetic variants and a separate exact double diagnostic."""
    if type(tick)is not int or not 0<=tick<=2**31-1:raise ValueError('absolute tick')
    x=finite(origin);rate=finite(frequency)
    if x<0 or rate<=0:raise ValueError('clock')
    if kind=='binary64':return finite(x+tick/rate)
    if single(x)!=x or single(rate)<=0:raise ValueError('clock precision')
    if kind=='last':return single(x+tick/rate)
    if kind=='each':return single(x+single(single(tick)/single(rate)))
    raise ValueError('clock type')
