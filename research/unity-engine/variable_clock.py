"""Diagnose honest variable-period fixed stepping. No engine state is modified.
Given a *recorded* delta and period series, test if the initial residual alone
predicts changes in the number of physics callbacks. Standard library only.
"""
from __future__ import annotations
import math

def valid(x):
    return type(x)in (int,float)and math.isfinite(x)
def predict(initial,period,steps):
    if not valid(period)or period<=0 or not valid(initial)or not 0<=initial<period:raise ValueError('initial residual')
    residue=float(initial);out=[]
    for d,h in steps:
        if not valid(d)or not valid(h)or d<0 or h<=0:raise ValueError('undefined time axis')
        advanced=residue+d
        n=math.floor(advanced/h)
        residue=advanced-h*n
        if not -1e-12<=residue<h+1e-12:raise ValueError('unstable step arithmetic')
        out.append(n)
    return out

def region(period,steps,counts):
    """The initial residual must belong to every half-open interval implied by counts.
    The counts are a measured target, never used for the forward prediction.
    """
    if not valid(period)or period<=0:raise ValueError('initial period')
    if not len(steps)==len(counts)or not len(steps):raise ValueError('measurements')
    lo,hi=0.,float(period);offset=0.
    first_narrow=None
    for i,((d,h),n)in enumerate(zip(steps,counts)):
        if not valid(d)or not valid(h)or d<0 or h<=0 or type(n)is not int or n<0:raise ValueError('clock observations')
        offset+=d-h*n
        low,high=max(lo,-offset),min(hi,h-offset)
        if high<=low:
            return dict(interval=None,first_incompatible=i,narrowed=first_narrow)
        if first_narrow is None and high-low<.99*period:first_narrow=i
        lo,hi=low,high
    return dict(interval=[lo,hi],first_incompatible=None,narrowed=first_narrow)
def verdict(value,original,interval,error=1e-7):
    if not all(valid(v)for v in (value,original,error))or error<0 or original<=0:raise ValueError('error tolerance')
    if interval is None:return 'incompatible model'
    a,b=interval
    if not(valid(a)and valid(b)and 0<=a<b<=original):raise ValueError('invalid phase region')
    if value+error<a or value-error>=b:return 'different'
    if value-error>=a and value+error<b:return 'supported'
    return 'boundary'
def inspect(initial,period,durations,steps):
    counts=predict(initial,period,durations)
    domain=region(period,durations,steps)
    differences=[k for k,(m,n)in enumerate(zip(counts,steps))if m!=n]
    return dict(n=len(steps),mismatch=len(differences),first=differences[0]if differences else None,
        predicted_steps=sum(counts),actual_steps=sum(steps),region=domain,
        verdict=verdict(initial,period,domain['interval']))
