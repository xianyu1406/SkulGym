"""Portable checks for closed sampling runs. No engine or third-party modules needed.
Do not use idle controls as a substitute for task-specific usable observations.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from dataclasses import dataclass
from typing import Iterable
from pathlib import Path
import json,math

@dataclass(frozen=True)
class Interval:
    lane:int
    index:int
    start:float
    end:float
    controls:int
    eligible:int|None
    steps:int|None
    engine_time:float|None
    outcome:str

def finite(v):
    return type(v)in (float,int)and math.isfinite(v)
def require(ok,reason):
    if not ok:raise ValueError(reason)
def aggregate(intervals:Iterable[Interval],expected_lanes:int,outer_duration:float|None=None):
    require(type(expected_lanes)is int and 1<=expected_lanes<=100000,'expected lanes')
    lanes=defaultdict(list);edges=Counter();endings=Counter();n=0;u=0;steps=0;timed=0.
    for r in intervals:
        require(type(r.lane)is int and type(r.index)is int and r.index>=0,'lane and sequence types')
        require(1<=r.lane<=expected_lanes,'unexpected lane')
        require(finite(r.start)and finite(r.end)and 0<=r.start<r.end,'a positive segment is required')
        require(type(r.controls)is int and r.controls>0,'invalid control count')
        require(r.eligible is None or(type(r.eligible)is int and 0<=r.eligible<=r.controls),'exposure outside measured range')
        require(r.steps is None or(type(r.steps)is int and r.steps>=0),'invalid physics count')
        require(r.engine_time is None or(finite(r.engine_time)and r.engine_time>=0),'invalid engine time')
        require(isinstance(r.outcome,str)and bool(r.outcome.strip()),'missing terminal status')
        lanes[r.lane].append(r);n+=r.controls
        u=u+r.eligible if u is not None and r.eligible is not None else None
        steps=steps+r.steps if steps is not None and r.steps is not None else None
        timed=timed+r.engine_time if timed is not None and r.engine_time is not None else None
        edges[r.start]+=1;edges[r.end]-=1;endings[r.outcome]+=1
    require(len(lanes)==expected_lanes,'missing lane')
    for timeline in lanes.values():
        previous=0.
        for i,r in enumerate(sorted(timeline,key=lambda v:v.index)):
            require(i==r.index and r.start>=previous,'segment skipped, reordered or overlapping')
            previous=r.end
    occupied=Counter();last=min(edges);running=0
    for at,delta in sorted(edges.items()):
        occupied[running]+=at-last;last=at;running+=delta
        require(0<=running<=expected_lanes,'broken coverage')
    width=max(edges)-min(edges)
    require(running==0 and math.isclose(sum(occupied.values()),width,rel_tol=1e-12,abs_tol=1.e-8),'interval union')
    if outer_duration is not None:require(finite(outer_duration)and outer_duration>=width,'lifecycle shorter than active window')
    return dict(controls=n,eligible=u,steps=steps,seconds=width,outcomes=dict(endings),
       control_rate=n/width,usable_rate=u/width if u is not None else None,
       speed=timed/width if timed is not None else None,overlap=occupied[expected_lanes]/width,
       inside_idle=occupied[0],outer_rate=n/outer_duration if outer_duration is not None else None,
       outer_usable=u/outer_duration if outer_duration is not None and u is not None else None)

@dataclass(frozen=True)
class PollFrame:
    index:int
    unresolved:int|None
    base_wait:bool
    applied:bool
    wait_s:float

def check_pacing(frames:Iterable[PollFrame],enabled:bool):
    """applied records the timing policy, not a claim that a positive wait was necessary.
    Multiple pending calls in one tick cannot cause multiple extra intervals.
    """
    require(type(enabled)is bool,'explicit mode')
    total=0;prev=0;bad=[];unknown=[];charge=0.;waited=0
    for i,f in enumerate(frames):
        require(type(f.index)is int and f.index==i,'invalid poll time')
        require(type(f.applied)is bool and type(f.base_wait)is bool,'flags')
        require(f.unresolved is None or type(f.unresolved)is int and f.unresolved>=0,'missing or invalid poll count')
        require(finite(f.wait_s)and f.wait_s>=0,'delay')
        if prev is None and enabled and not f.base_wait:unknown.append(i)
        else:
            expected=f.base_wait or bool(enabled and prev)
            if f.applied!=expected or(f.wait_s>0 and not expected):bad.append(i)
            elif expected and not f.base_wait:charge+=f.wait_s;waited+=1
        prev=f.unresolved;total+=1
    require(total>0,'missing trace')
    return dict(n=total,conflicts=bad,unknown=unknown,extra_ticks=waited,extra_s=charge,
                final_pending=prev,observed_ok=not bad and not unknown)

def verify(file):
    record=json.loads(file.read_bytes());samples=[]
    for demo in record['cases']:
        data=[Interval(**v)for v in demo['intervals']]
        result=aggregate(data,demo['lanes'],demo['lifecycle'])
        for k,v in demo['expected'].items():
            require(result[k] is not None and math.isclose(result[k],v,rel_tol=1.e-9,abs_tol=1.e-7),'inconsistent consumer summary')
        samples.append(result)
    require(sum(v['controls']for v in samples)==record['total']and len(samples)==4,'coverage')
    print('PASS portable timing, controls',record['total'])
if __name__=='__main__':verify(Path(__file__).parent/'data/sampling-example.json')
