"""Retain continuous rooms and independently logged terminal damage.

Sparse rosters describe what the player observed, not all active objects or the
cause of a hit. Horizontal concentration and zero-output runs are diagnostics,
not labels of navigation failure. No model, scheduler or action is invoked.
"""
import collections
import gzip
import json
from pathlib import Path
import sys
import numpy as np
from actor_review import load_actor
from engine_run import envroot,must,read,save,sha,slug

def longest(mask):
    edges=np.diff(np.r_[False,mask,False].astype('i1'))
    start=np.flatnonzero(edges==1);stop=np.flatnonzero(edges==-1)
    if not len(start):return dict(n=0,start=None)
    sizes=stop-start;pos=int(np.argmax(sizes))
    return dict(n=int(sizes[pos]),start=int(start[pos]))

def concentration(x,width=2.):
    if not len(x):return dict(n=0,lo=None,hi=None)
    a=np.sort(x);counts=np.searchsorted(a,a+width,'right')-np.arange(len(a))
    i=int(counts.argmax())
    return dict(n=int(counts[i]),lo=float(a[i]),hi=float(a[i]+width))

def delta(x,final):
    return np.diff(np.r_[x,final])

def inventory(o):
    return {k:o.get(k) for k in ('frame','map','chapter','skull','nextSkull','items','essence','tech','upgrades','gold','bones')}

def raw_rooms(m,h,labels,end,sparse):
    n=len(m['tick'])
    must(n==end['frame'] and np.array_equal(m['tick'],np.arange(n)) and
       np.all(np.diff(m['room'])>=0),'control sequence')
    changes={k:delta(m[k],end[k])for k in ('taken','damage','hp','maxHp','kills','shield')}
    must(all(np.min(changes[k])>=0 for k in ('damage','taken','kills')),'reset cumulative input')
    ticks=[v['frame'] for v in sparse]
    must(ticks and all(0<=t<=n for t in ticks) and ticks==sorted(ticks),'sparse ticks')
    applied=(m['sampled']==(1<<18)-1)&(m['held']==m['requested'])&(m['bind']==m['unity'])
    must(np.all(applied),'command stream')
    ready=(m['scale']>0)&(m['blocked']==0)&(m['dialogue']==0)&(m['interacting']==0)
    active=ready&(m['enemyCount']>0)
    buttons=m['pressed'].astype('i4')
    edges=np.r_[0,np.flatnonzero(np.diff(m['room']))+1,n].tolist()
    rooms=[];times=np.r_[m['before'],m['end'][-1]]/h
    for i,j in zip(edges,edges[1:]):
        den=slice(i,j);r=int(m['room'][i]);f=active[den];attack=(buttons[den]&(64|128|256))>0
        history=sparse[int(np.searchsorted(ticks,i)):int(np.searchsorted(ticks,j))]
        same=[v for v in history if v['room']==r]
        present=[v for v in same if v.get('enemyNames')]
        roster=collections.Counter()
        for v in present:roster|=collections.Counter(v['enemyNames'])
        heads=collections.Counter(labels[int(x)] for x in m['skull'][den][f])
        dx=changes['damage'][den];hurt=changes['taken'][den];hp=changes['hp'][den]
        loss=longest(f&(dx<=0))
        if loss['n']:loss['start']+=i
        stats=dict(n=j-i,seconds=float(times[j]-times[i]),available=int(ready[den].sum()),combat=int(f.sum()),
               incoming=float(hurt.sum()),injury_events=int(np.sum(hurt>0)),outgoing=float(dx.sum()),hits=int(np.sum(dx>0)),
               kills=int(changes['kills'][den].sum()),hp_rises=float(np.clip(hp,0,None).sum()),health_loss=float(np.clip(-hp,0,None).sum()),
               health_limit_changes=int(np.count_nonzero(changes['maxHp'][den])),dashes=int(np.sum(f&((buttons[den]&32)>0))),
               swaps=int(np.sum(f&((buttons[den]&512)>0))),attacks=int(np.sum(f&attack)),
               action_held=int(np.sum(f&((m['held'][den].astype('i4')&(64|128|256))>0))),
               in_band=concentration(m['footX'][den][f]),no_output=loss)
        at=int(np.flatnonzero(f)[0])+i if np.any(f)else None
        def state(k):
            if k is None:return None
            if k==n:return {key:end[key] for key in ('frame','hp','maxHp','shield','skull','nextSkull','taken','damage')}
            return dict(frame=k,hp=float(m['hp'][k]),maxHp=float(m['maxHp'][k]),shield=float(m['shield'][k]),
                skull=labels[int(m['skull'][k])],nextSkull=labels[int(m['second'][k])],taken=float(m['taken'][k]),damage=float(m['damage'][k]))
        rooms.append(dict(room=r,begin=i,stop=j,entry=state(i),first=state(at),after=state(j),terminal=j==n,
            snapshots=len(history),other_room=len(history)-len(same),first_seen=inventory(same[0])if same else None,
            first_roster=inventory(present[0])if present else None,observed=dict(roster),
            last_seen=dict(frame=present[-1]['frame'],enemies=present[-1]['enemyNames'])if present else None,
            heads=dict(heads),measures=stats))
    must(sum(z['measures']['n']for z in rooms)==n and
       all(abs(sum(z['measures'][name] for z in rooms)-end[key]+m[key][0])<1.e-4
       for name,key in [('incoming','taken'),('outgoing','damage'),('kills','kills')]),'endpoints')
    return rooms

def analyze(tag,names):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(tag)+'_room_pressure.json')
    refs={};cases=[]
    must(names and len(set(names))==len(names),'labels')
    for k in names:
        src=e/'核验'/(slug(k)+'_rooms.json');q=read(src);refs[k]=sha(src)
        must(q['qualified'] and q['summary']['all_confirmed'],'valid control')
        for lane in q['lanes']:
            folder=e/'实验'/(k+'_clients')/('slot%02d'%lane['slot'])
            tail=folder/'e000/result.json';final=read(tail)['endpoint']
            mirror=dict(taken='taken',health='hp',damage='damage',n='frame',room='room')
            must(all(lane[a]==final[b] for a,b in mirror.items())and sha(folder/'states.jsonl.gz')==lane['readings']
                 and sha(folder/'actor.f64')==lane['meter'],'integrity')
            m,h,w,l=load_actor(folder)
            with gzip.open(folder/'states.jsonl.gz','rt',encoding='utf-8-sig')as f:
                data=[{k:v for k,v in json.loads(line).items() if k in
                    ('room','frame','map','chapter','skull','nextSkull','items','essence','tech','upgrades','gold','bones','enemyNames')} for line in f]
            rooms=raw_rooms(m,h,l,final,data)
            cases.append(dict(label=k,slot=lane['slot'],stop=lane['cause'],terminal=sha(tail),labels=sha(folder/'actor.labels'),
                columns=sha(folder/'actor.columns'),rooms=rooms))
            print(k,lane['slot'],lane['cause'],len(rooms),max(r['measures']['incoming']for r in rooms))
    result=dict(code=sha(Path(__file__)),refs=refs,processes=cases,scope='Repeated engineering starts, all rooms, all terminals. Entry is first control at this room. Assign a boundary change to the control just sent. Sparse rosters can omit units. HP increase includes changes to maximum health. Inputs are not confirmed attacks or effective dodges.')
    if p.exists():must(read(p)==result,'repeat')
    else:save(p,result)
if __name__=='__main__':analyze(sys.argv[1],sys.argv[2:])
