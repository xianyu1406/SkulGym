"""Symptom candidates in irregular observations, not a gameplay policy.

Times are controller indices. Only observed endpoints and the intervening full
command stream are available. Movement between snapshots may be missed. A
flagged interval is not automatically an error, avoidable delay or a death cause.
"""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass
from bisect import bisect_left
from pathlib import Path
import json,math,sys
MOVEMENT=1|2|16|32
PROFILES=(120,180,300)

def check(ok,k):
    if not ok:raise ValueError(k)
@dataclass(frozen=True)
class Point:
    tick:int
    xy:tuple
    stable:tuple
    valid:bool
    enemies:bool=False
    focus:bool=False
    label:str=''
    room:int=0
    reason:str=''
    hurt:float=0.

def primitives(start,end,commands):
    move=reverse=last=used=dash=jump=0
    for i in range(start,end):
        key=commands[i]
        if key&MOVEMENT:move+=1
        if key&2048:used+=1
        if key&32 and (not i or not commands[i-1]&32):dash+=1
        if key&16 and (not i or not commands[i-1]&16):jump+=1
        cur=key&3
        if not cur:continue
        reverse+=int(bool(last)and cur!=last);last=cur
    return dict(move=move,flips=reverse,interact=used,dashes=dash,jumps=jump)
def classify(length,move,reverse,direct,max_dist,trace):
    check(0<=move<=length and length>0 and 0<=reverse<=move and
          all(math.isfinite(v)and v>=0 for v in (direct,max_dist,trace))and
          direct<=max_dist+1e-7 and max_dist<=trace+1e-7,'window metrics')
    if move*4<length:return ()
    flags=[]
    if max_dist<=1.5 and direct<=.5:flags.append('confined')
    if trace>=6 and direct*4<=trace and reverse>=4:flags.append('return')
    return tuple(flags)

def detect(points,controls,horizon):
    check(horizon in PROFILES,'registered scale')
    for a,b in zip(points,points[1:]):check(0<=a.tick<b.tick<len(controls),'sampling order')
    ticks=[p.tick for p in points]
    # Last index of each run with matching observed progress and valid inputs.
    high=[i for i in range(len(points))]
    for i in reversed(range(len(points)-1)):
        a=points[i];b=points[i+1]
        if a.valid and b.valid and b.tick-a.tick<=60 and a.stable==b.stable and a.room==b.room and a.label==b.label:
            high[i]=high[i+1]
    spans=[];possible=0;move_windows=0
    for i,a in enumerate(points):
        if points[high[i]].tick-a.tick<horizon:continue
        j=bisect_left(ticks,a.tick+horizon,i+1,high[i]+1);b=points[j]
        possible+=1
        u=primitives(a.tick,b.tick,controls)
        if u['move']*4<b.tick-a.tick:continue
        move_windows+=1
        region=points[i:j+1]
        path=sum(math.dist(k.xy,l.xy)for k,l in zip(region,region[1:]))
        radius=max(math.dist(a.xy,k.xy)for k in region)
        net=math.dist(a.xy,b.xy)
        why=classify(b.tick-a.tick,u['move'],u['flips'],net,radius,path)
        if not why:continue
        if spans and spans[-1][1]>=i:
            spans[-1][1]=j;spans[-1][2].update(why);spans[-1][3]+=1
        else:spans.append([i,j,set(why),1,(net,radius,path,u)])
    rows=[]
    for i,j,why,num,witness in spans:
        region=points[i:j+1];a=points[i];b=points[j];codes=Counter(t.reason for t in region)
        future=[k for k in points[j+1:]if k.tick<=b.tick+60 and k.room==a.room]
        u=primitives(a.tick,b.tick,controls)
        rows.append(dict(start=a.tick,stop=b.tick,room=a.room,trace=a.label,classes=sorted(why),windows=num,
            samples=len(region),enemies=any(k.enemies for k in region),focus=any(k.focus for k in region),
            main=codes.most_common(1)[0][0],after_seen=len(future),after_steps=max([p.tick-b.tick for p in future]or [0]),
            later_hurt=max([p.hurt-b.hurt for p in future]+[0]),inputs=u,
            first=dict(net=witness[0],radius=witness[1],path=witness[2],buttons=witness[3])))
    return dict(horizon=horizon,eligible=possible,moving=move_windows,candidates=rows,summary=summarize(rows))

def summarize(rows):
    check(all(t['start']<t['stop']and t['windows']>=1 and set(t['classes'])<=set(('return','confined'))and
       t['classes']and 0<=t['inputs']['move']<=t['stop']-t['start']for t in rows),'observed')
    check(all(u['stop']<v['start']for u,v in zip(rows,rows[1:])),'overlapping evidence')
    return dict(spans=len(rows),controls=sum(t['stop']-t['start']for t in rows),
        with_enemy=sum(t['enemies']for t in rows),focus=sum(t['focus']for t in rows),
        seen_hurt=sum(t['later_hurt']>0 for t in rows),active_controls=sum(t['inputs']['move']for t in rows),
        interaction=sum(t['inputs']['interact']for t in rows),reversals=sum(t['inputs']['flips']for t in rows))
def verify(a):
    check(a['schema']=='route-diagnostics/v1' and len({t['actions']for t in a['runs']})==len(a['runs'])>0,'source')
    for t in a['runs']:
        m=t['observations']
        check(m['sampled']+m['unsampled']==m['rows']-1 and m['unmatched']<=m['sampled'] and
           m['unsampled_changes']<=m['unsampled']and m['interaction_sent']<=m['interaction_intent'],'coverage')
        check([z['horizon']for z in t['results']]==list(PROFILES),'scale')
        for z in t['results']:
            check(z['summary']==summarize(z['candidates'])and z['summary']['controls']<=t['controls']and
                  all(0<=r['start']<r['stop']<=t['controls']for r in z['candidates']),'output')
    return [r['results'][1]['summary']for r in a['runs']]
if __name__=='__main__':
    for r in verify(json.loads(Path(sys.argv[1]).read_bytes())):print(r)
