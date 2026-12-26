"""Measure system commit with bracketing process samples. Preserve the original hard guard.
Only the additional transient reserve can be re-observed while a lane is still empty.
"""
from __future__ import annotations
import math,time
from resources import ResourceMeter,M

def evaluate(left,right,span,limit):
    if not math.isfinite(span)or span<0:raise ValueError('sample interval')
    raw=[*left.values(),*right.values()]
    if any(type(k)is not int or k<0 for k in raw):raise ValueError('private measurement')
    if any(v>limit*M for v in raw):return None,'private'
    if set(left)!=set(right):return None,'membership'
    if span>.025:return None,'span'
    # Crediting too much occupied private memory would reduce the reserve.
    # Bound credited amounts by the smaller reading, rounded down to MiB.
    return [min(left[k],right[k])//M for k in sorted(left)],None

def transition(prior,problems):
    hard=set(problems)-{'reserve swing','membership','span'}
    if hard:return 'denied',0
    if problems:return 'waiting',0
    return ('admitted'if prior else'waiting'),prior+1

def peers(lab):
    return {i:p.memory_info().private for i,(child,p)in lab.live.items()if child.poll()is None}

def screen(lab,prior):
    meter=ResourceMeter([lab.d,lab.e]);points=[];streak=0
    earlier=lab.condition(prior['sample'],prior['peers'])
    if set(earlier['reasons'])-{'reserve swing'}:
        meter.close()
        return dict(status='denied',legacy=earlier,attempts=[],reasons=earlier['reasons'])
    try:
        for i in range(33):
            # ResourceMeter primes a per-thread CPU counter at construction.
            # Even the first interval must contain a quarter second before
            # interpreting a sampled load as a reason to refuse admission.
            previous=time.perf_counter()
            while True:
                left=.25-(time.perf_counter()-previous)
                if left<=0:break
                time.sleep(left)
            lab.protect()
            cpu_span=time.perf_counter()-previous
            sensor=meter.sample(True)
            if i==0:sensor['cpu']=max(sensor['cpu'],prior['sample']['cpu'])
            with lab.mutex:
                begin=time.perf_counter()
                a=peers(lab);sample=meter.os.snapshot();b=peers(lab)
                elapsed=time.perf_counter()-begin
            sensor.update(sample);sensor['at']=time.time()
            credit,problem=evaluate(a,b,elapsed,lab.guard.ceiling)
            guard=lab.condition(sensor,credit if credit is not None else [])
            problems=guard['reasons'].copy()
            if problem:problems.append(problem)
            back,streak=transition(streak,problems)
            points.append(dict(left=a,right=b,seconds=elapsed,cpu_minimum_seconds=cpu_span,sample=sensor,peers=credit,bounds=guard,issue=problem,state=back))
            if back!='waiting':break
        return dict(status=back,legacy=earlier,attempts=points,reasons=problems or ([]if back=='admitted'else['no stable pair']))
    finally:meter.close()
def verify(result,guard,evaluator):
    if result['status']!='admitted'or not 2<=len(result['attempts'])<=33:raise ValueError('no admission')
    if set(result['legacy']['reasons'])-{'reserve swing'}:raise ValueError('original guard')
    streak=0
    for i,p in enumerate(result['attempts']):
        if not math.isfinite(p['cpu_minimum_seconds'])or p['cpu_minimum_seconds']<.25:raise ValueError('CPU sample interval')
        left={int(k):v for k,v in p['left'].items()};right={int(k):v for k,v in p['right'].items()}
        q,problem=evaluate(left,right,p['seconds'],guard.ceiling)
        actual=evaluator(p['sample'],q if q is not None else [])
        if actual!=p['bounds']or problem!=p['issue']or p['peers']!=q:raise ValueError('measurement drift')
        state,streak=transition(streak,actual['reasons']+([problem]if problem else []))
        if state!=p['state']or (state!='admitted'if i==len(result['attempts'])-1 else state!='waiting'):raise ValueError('screening order')
    return True
