"""Offline consistency diagnostic for observed variable fixed periods.
Inputs are clocks only. No writes, and no feedback from measured physics counts.
"""
from __future__ import annotations
import math
from dataclasses import dataclass

@dataclass(frozen=True)
class Budget:
    callbacks:int
    residual:float
    distance_to_edge:float

def schedule(initial,intervals,periods):
    """Predict step budgets, including a genuine interval of zero elapsed time.
    Receives the period expected to apply within each interval. Simulate
    durations, not effects. Do not use across forced engine-time resets.
    """
    if not math.isfinite(initial)or initial<0:raise ValueError('invalid opening clock difference')
    carry=initial
    for delta,period in zip(intervals,periods,strict=True):
        if not(0<=delta and 0<period and math.isfinite(delta)and math.isfinite(period)):
            raise ValueError('unknown, negative or zero fixed period')
        carry+=delta
        steps=math.floor(carry/period)
        carry-=period*steps
        yield Budget(steps,carry,min(carry,period-carry))

def ranges(period,steps,elapsed):
    """Find the possible starting offset conditional on an observed step history.
    For diagnosis only, never for fitting the starting value in a prediction test.
    """
    low=0.;high=math.inf;paid=0.;consumed=0.
    for h,n,dt in zip(period,steps,elapsed,strict=True):
        if not(0<h and dt>=0 and n>=0 and n==int(n)):raise ValueError('wrong period, count, elapsed')
        consumed+=dt;paid+=n*h
        low=max(low,paid-consumed);high=min(high,paid+h-consumed)
        if low>=high:return None
    return low,high
