"""Event-level research diagnostics. Pure Python 3.11, no game-specific constants.

Input is an append-only list of proposal windows, consecutive local ticks within
one episode and action epoch. An adapter defines tokens, readback semantics and
tick duration. The evaluator never sends a command or estimates counterfactual reward.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from math import isfinite
import json
VERSION='decision-evidence/1'
def require(value,why):
    if not value:raise ValueError(why)
def natural(x):
    return type(x)is int and x>=0
def text(x):
    return type(x)is str and bool(x.strip())
def finite(x):
    return type(x)in (int,float)and isfinite(x)
def tokens(values,nullable=False):
    if values is None and nullable:return
    require(type(values)is list and all(text(x)for x in values)and len(values)==len(set(values)),'action tokens')
def check_event(e):
    require(e['schema']==VERSION,'schema')
    for k in ('episode','scope','unit','branch','request','token'):require(text(e[k]),k)
    require(natural(e['tick'])and natural(e['response_ticks'])and e['response_ticks']>=1,'tick')
    require(e['ruling']in ('admit','reject','unknown'),'ruling')
    tokens(e['prior_option'],True)
    require(type(e['signals'])is dict and all(text(k) and (v is None or finite(v))for k,v in e['signals'].items()),'signals')
    require(type(e['stages'])is list,'stages')
    for stage in e['stages']:
        require(text(stage['name']),'stage name')
        tokens(stage['command'],True)
    q=e['frames']
    require(type(q)is list and bool(q),'observation window')
    prev=-1;wall=None
    for s in q:
        require(natural(s['tick'])and prev<s['tick'],'duplicate or reversed observations')
        require(text(s['scope'])and type(s['live'])is bool,'frame scope')
        require(s['read']is None or type(s['read'])is bool,'readback')
        require(s['executing']is None or type(s['executing'])is bool,'response')
        require(s['ms']is None or finite(s['ms'])and s['ms']>=0 and (wall is None or s['ms']>=wall),'wall clock')
        tokens(s['sent'],True)
        for k in ('queued','released'):require(s[k]is None or text(s[k]),'scheduler evidence')
        prev=s['tick']
        if s['ms']is not None:wall=s['ms']
    require(any(s['tick']==e['tick'] and s['scope']==e['scope']for s in q),'missing decision tick')
    effects=set()
    for obs in e['effects']:
        require(text(obs['metric'])and text(obs['unit'])and natural(obs['horizon'])and obs['horizon']>0,'effect')
        key=(obs['metric'],obs['horizon'])
        require(key not in effects,'duplicate effect')
        effects.add(key)
        if obs['status']=='observed':require(finite(obs['value']),'measured effect')
        else:require(obs['status']in ('censored','missing','not_applicable')and obs['value']is None,'ambiguous effect')
    return True

def provisional(e):
    """Read/response refer only to the requested token. An unknown stays None."""
    check_event(e)
    frames={s['tick']:s for s in e['frames']}
    def at(step):return frames.get(step)
    def valid(s):return s is not None and s['live']and s['scope']==e['scope']
    key=e['token'];t=e['tick'];origin=at(t)
    def has(s):return None if not s or s['sent']is None else key in s['sent']
    result=dict(episode=e['episode'],unit=e['unit'],scope=e['scope'],request=e['request'],tick=t,
        token=key,branch=e['branch'],ruling=e['ruling'],raw=has(origin),path=None,dispatch=None,
        read=None,transition=None,transition_tick=None,status='unknown',proposal_clock=origin['ms'],dispatch_clock=None)
    def end(status):result['status']=status;return result
    if e['ruling']=='reject':return end('rejected')
    if e['ruling']!='admit':return end('missing_ruling')
    if not valid(origin):return end('inactive')
    if has(origin)is None:return end('missing_output')
    if has(origin):
        old=at(t-1)
        if t==0 and e.get('released_at_reset')is not True:return end('missing_predecessor')
        if t>0 and (not valid(old)or has(old)is None):return end('missing_predecessor')
        if t>0 and has(old):return end('already_held')
        u=t;path='immediate'
    elif origin['queued']is not None:
        id0=origin['queued'];u=t+1
        while True:
            current=at(u)
            if not valid(current)or has(current)is None:return end('queue_censored')
            if current['released']==id0:
                if not has(current):return end('queue_without_command')
                break
            if current['released']is not None or has(current):return end('unlinked_command')
            if current['queued']not in (None,id0):return end('superseded')
            u+=1
        path='scheduled'
    else:return end('no_proven_dispatch')
    result.update(path=path,dispatch=u,dispatch_clock=at(u)['ms'])
    if not valid(at(u+1)):return end('read_censored')
    result['read']=at(u+1)['read']
    if result['read']is None:return end('read_unknown')
    if not result['read']:return end('read_negative')
    if at(u)['executing']is None:return end('response_baseline_unknown')
    if at(u)['executing']:return end('response_already_active')
    for f in range(u+1,u+e['response_ticks']+1):
        item=at(f)
        if not valid(item)or item['executing']is None:return end('response_censored')
        # Observation happens before this tick's outgoing command.
        if item['executing']:
            result['transition']=True;result['transition_tick']=f;return end('observed_start')
        if has(item)is None:return end('missing_output_in_response')
        if has(item)and not has(at(f-1)):return end('competing_command')
    result['transition']=False;return end('no_start_in_window')

def evaluate(events):
    """Resolve collisions before assigning credit. One effect cannot count twice."""
    claims=defaultdict(list);onsets=defaultdict(list);seen=set();rows=[];unit={};clock={}
    for e in events:
        row=provisional(e);request=(e['episode'],e['request'])
        require(request not in seen,'duplicate request')
        require(unit.setdefault(e['episode'],e['unit'])==e['unit'],'mixed initial conditions')
        seen.add(request);rows.append(row)
        for sample in e['frames']:
            shared=(e['episode'],sample['tick'])
            common=(sample['scope'],sample['live'],sample['ms'],sample['sent'])
            require(clock.setdefault(shared,common)==common,'inconsistent shared frame')
            specific=(*shared,e['token'])
            observed=sample['read'],sample['executing']
            require(clock.setdefault(specific,observed)==observed,'inconsistent action readback')
        if row['dispatch']is not None:
            link=e['episode'],e['scope'],e['token']
            claims[(*link,row['dispatch'])].append(row)
            if row['transition_tick']is not None:onsets[(*link,row['transition_tick'])].append(row)
    for linked in claims.values():
        if len(linked)<2:continue
        for row in linked:
            row.update(path=None,dispatch=None,dispatch_clock=None,read=None,transition=None,transition_tick=None,status='disputed_dispatch')
    for linked in onsets.values():
        if len(linked)<2:continue
        for row in linked:
            if row['status']!='disputed_dispatch':row.update(transition=None,transition_tick=None,status='disputed_response')
    return rows
def summary(rows):
    layers=defaultdict(list)
    for row in rows:layers[row['branch']].append(row)
    result={}
    for branch,data in sorted(layers.items()):
        n=len(data)
        count=lambda key,val:sum(x[key]==val for x in data)
        entry=dict(requests=n,raw_same=count('raw',True),admitted=count('ruling','admit'),
           linked=n-count('dispatch',None),immediate=count('path','immediate'),scheduled=count('path','scheduled'),
           acknowledged=count('read',True),not_read=count('read',False),response=count('transition',True),
           measured_no_start=count('transition',False),unknown_response=count('transition',None),
           statuses=dict(Counter(v['status']for v in data)))
        require(n>=entry['admitted']>=entry['linked']>=entry['acknowledged']>=entry['response']+entry['measured_no_start'],'ordering')
        require(entry['immediate']+entry['scheduled']==entry['linked'],'dispatch totals')
        result[branch]=entry
    return result
def target_state(before,requested,after):
    """Audit a planned state change without assuming a missing command receipt.
    The caller provides one resource/attribute vector within a single lineage.
    """
    for item in (before,requested,after):
        require(text(item['scope'])and natural(item['revision'])and type(item['values'])is dict,'state identity')
        require(all(text(k)and (v is None or natural(v))for k,v in item['values'].items()),'state values')
    require(before['scope']==requested['scope']==after['scope']and before['revision']==requested['revision']<after['revision'],'stale request or wrong lineage')
    require(requested['values'],'empty objective')
    marks={}
    for k,target in requested['values'].items():
        old=before['values'].get(k);new=after['values'].get(k)
        if old is None or new is None or target is None:status='unobserved'
        elif new!=target:status='target_absent'
        elif old==target:status='previously_satisfied'
        else:status='newly_satisfied'
        marks[k]=status
    return dict(attributes=marks,confirmed_command=None,
        matches=None if 'unobserved'in marks.values()and 'target_absent'not in marks.values()else 'target_absent'not in marks.values())

