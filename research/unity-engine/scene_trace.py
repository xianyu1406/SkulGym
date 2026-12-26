"""Portable, read-only checks of measured scene readiness and the scope of load settings.
No game dependencies. Labels are relative to a single private process.
"""
from __future__ import annotations
from collections import Counter, namedtuple
from itertools import groupby
from hashlib import sha256
import struct, math

HEAD=struct.Struct('<7iq')
VISIT=struct.Struct('<8iq6d')
Event=namedtuple('Event','kind step frame fixed loads missing frozen priority ticks time physical a b c d')

def require(ok,why):
    if not ok:raise ValueError(why)

def read_stream(data):
    require(len(data)>=HEAD.size,'empty')
    version,n,m,eligible,writes,restores,requested,freq=HEAD.unpack_from(data)
    require(version==1 and 0<n<=m<=32768 and 0<=writes==restores<=eligible<=n and freq>0,'header')
    require(len(data)==HEAD.size+m*VISIT.size,'length')
    raw=[Event(*x)for x in VISIT.iter_unpack(data[HEAD.size:])]
    return dict(n=n,size=m,eligible=eligible,writes=writes,target=requested,frequency=freq), raw

def windows(frame,freq):
    hits=[]
    for active,rows in groupby(enumerate(frame),lambda item:item[1].missing==1):
        if not active:continue
        rows=list(rows)
        a,start=rows[0];b=rows[-1][0]+1
        closed=b<len(frame)
        hits.append(dict(first=a,beyond=b,frames=b-a,elapsed=(frame[b].ticks-start.ticks)/freq if closed else None,
                         right_censored=not closed,priorities=sorted({r.priority for _,r in rows}),
                         all_frozen=all(r.frozen==1 for _,r in rows),all_loading=all(r.loads>0 for _,r in rows)))
    return hits

def state(event):
    return sha256(struct.pack('<4d',event.a,event.b,event.c,event.d)).hexdigest()

def verify(data,passive):
    info,raw=read_stream(data);end=info['n']
    require(raw[0].kind==0 and sum(r.kind==0 for r in raw)==1,'start')
    cursor=0;owned=False;activity=0;writes=0;prior=None;frame=[];marks=[];stamps=Counter()
    changes=[];last=None;last_clock=None;old_state=None
    for r in raw:
        require(0<=r.kind<=11 and r.step==cursor and r.loads>=0 and r.frozen in (0,1),'order')
        require(r.missing in ((0,1)if r.kind==8 else (-1,)),'missing flag')
        require(all(math.isfinite(x)for x in r[-6:]),'nonfinite observation')
        require(last_clock is None or (r.ticks>=last_clock.ticks and r.frame>=last_clock.frame and r.fixed>=last_clock.fixed),'time')
        last_clock=r;stamps[r.kind]+=1
        h=state(r)
        if old_state!=h and cursor==0:changes.append(dict(kind=r.kind,age=r.frame-raw[0].frame,state=h))
        if r.kind==10:
            require(not passive and not owned and cursor<end and r.priority==info['target'],'write')
            require(r.frozen and r.loads>0,'scope')
            owned=True;writes+=1
            prior=last.priority if last is not None else None
        elif r.kind==11:
            require(owned and r.priority==prior and r.priority!=info['target'],'restore')
            owned=False;prior=None
        elif r.kind==8:
            require(cursor<end and (not frame or r.frame==frame[-1].frame+1),'update')
            ok=bool(r.missing and r.frozen and r.loads>0)
            activity+=int(ok)
            require(not owned or ok,'out of scope')
            if ok and not passive:require(r.priority==info['target'],'not applied')
            frame.append(r)
            cursor+=1
        if r.kind not in (8,9):
            marks.append(dict(kind=r.kind,step=r.step,frame=r.frame-raw[0].frame,fixed=r.fixed-raw[0].fixed,
                      state=h,priority=r.priority,elapsed=(r.ticks-raw[0].ticks)/info['frequency']))
        old_state=h;last=r
    require(not owned and cursor==end and activity==info['eligible']and writes==info['writes'],'accounting')
    require(stamps[1]==stamps[7]==1 and stamps[6]>=1,'seed and handoff')
    require(next(i for i,r in enumerate(raw)if r.kind==1)<next(i for i,r in enumerate(raw)if r.kind==7)<raw.index(frame[0]),'handoff order')
    info.update(initiated=stamps[9],observed=sorted({r.priority for r in frame}),reset_events=marks,reset_changes=changes,
                first_state=state(frame[0]),reset_updates=frame[0].frame-raw[0].frame,
                reset_seconds=(frame[0].ticks-raw[0].ticks)/info['frequency'],loads=windows(frame,info['frequency']))
    return info,frame

def first_difference(a,b):
    require(len(a)>0 and len(b)>0,'empty state')
    for j,(x,y) in enumerate(zip(a,b)):
        if x!=y:return j
    return None if len(a)==len(b) else min(len(a),len(b))
