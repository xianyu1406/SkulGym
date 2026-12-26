"""Portable independent denominator checks. Actual cold cohorts, not a speed forecast.
An interval starts with a client's first control and ends at its last response.
"""
from __future__ import annotations
from dataclasses import dataclass
from statistics import geometric_mean
from collections import defaultdict
import math

@dataclass(frozen=True)
class Segment:
    lane:int
    start:float
    stop:float
    controls:int
    usable:int
    terminal:str

def real(x):
    if type(x)not in (float,int)or not math.isfinite(x):raise ValueError('finite time required')
    return x
def combine(segments,*,inclusive,dispatch,expected_width):
    if type(expected_width)is not int or expected_width<=0:raise ValueError('width')
    segments=list(segments)
    if not segments:raise ValueError('no segments')
    groups=defaultdict(list);events=[];n=q=0
    for s in segments:
        if type(s.lane)is not int or not 1<=s.lane<=expected_width:raise ValueError('lane identity')
        if real(s.start)>=real(s.stop):raise ValueError('empty window')
        if type(s.controls)is not int or type(s.usable)is not int or not 0<=s.usable<=s.controls or not s.controls:raise ValueError('counts')
        if not isinstance(s.terminal,str) or not s.terminal:raise ValueError('terminal cause')
        groups[s.lane].append((s.start,s.stop));events.extend([(s.start,1),(s.stop,-1)])
        n+=s.controls;q+=s.usable
    if len(groups)!=expected_width:raise ValueError('missing lane')
    for series in groups.values():
        ordered=sorted(series)
        if any(a[1]>b[0]for a,b in zip(ordered,ordered[1:])):raise ValueError('overlap in one lane')
    events.sort();last=events[0][0];occupancy=[0.]*(expected_width+1)
    live=0
    for when,step in events:
        occupancy[live]+=when-last;live+=step;last=when
    duration=events[-1][0]-events[0][0]
    if live or not math.isclose(sum(occupancy),duration)or not 0<duration<=real(inclusive)<=real(dispatch):
        raise ValueError('time containment')
    return dict(controls=n,usable=q,active=duration,occupancy=occupancy,overlap=occupancy[-1]/duration,
        control_hz=n/duration,combat_hz=q/duration,inclusive_hz=n/inclusive,combat_inclusive=q/inclusive,
        dispatch_hz=n/dispatch,dispatch_combat=q/dispatch)
def ratio(measures,single,metric):
    def avg(group):
        v=[real(s[metric])for s in group]
        if not v or min(v)<0:raise ValueError('work')
        return 0. if min(v)==0 else geometric_mean(v)
    d=avg(single)
    return avg(measures)/d if d else None
