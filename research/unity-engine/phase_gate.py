"""A pre-play veto for incompatible fixed-update schedules. Standard library only.

Compute a half-open interval of initial residuals that would give the same
per-input step counts. A match says nothing about hidden RNG or hit order.
Only for a known, constant fixed period and a pre-recorded input clock.
"""
import math

def feasible(initial,period,intervals):
    if not math.isfinite(initial)or not math.isfinite(period)or period<=0:raise ValueError('clock')
    base=initial%period
    low=0.;high=period;elapsed=0.
    for dt in intervals:
        if not math.isfinite(dt)or dt<=0:raise ValueError('irregular or missing time')
        elapsed+=dt
        steps=math.floor((base+elapsed)/period)
        low=max(low,steps*period-elapsed)
        high=min(high,(steps+1)*period-elapsed)
    if not low<=base<high:raise ValueError('ill-conditioned clock boundary')
    return low,high

def status(phase,period,bounds,uncertainty=1e-7):
    if not math.isfinite(phase)or not math.isfinite(uncertainty)or uncertainty<0:raise ValueError('unknown precision')
    low,high=bounds
    if not(0<=low<high<=period):raise ValueError('interval bounds')
    point=phase%period
    if point+uncertainty<low or point-uncertainty>=high:return 'different'
    if point-uncertainty>=low and point+uncertainty<high:return 'compatible'
    return 'uncertain'
