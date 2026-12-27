"""Audit intent vs observed displacement, retaining adverse, neutral and excluded windows.

The only data source is each isolated real-engine trajectory. There are no
control modifications or dependency on future states at inference time.
"""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys

import numpy as np

from actor_review import inspect_updates,load_actor
from engine_run import envroot,must,read,sha,save,slug

def horizontal(mask):
    return int(bool(mask&2))-int(bool(mask&1))

def events(m,names,h):
    keys=m['requested'].astype('i4')
    held=m['held'].astype('i4')
    pressed=m['pressed'].astype('i4')
    dash=(pressed&32)!=0
    swap=(pressed&512)!=0
    clear=((m['blocked']==0)&(m['dialogue']==0)&(m['interacting']==0)&
            (m['scale']>0)&(m['hp']>0)&(m['hasDash']==1))
    applied=(held==keys)&(m['sampled']==(1<<18)-1)&(m['unity']==m['bind'])
    x=m['footX'];room=m['room'];skull=m['skull']
    last=None
    for now in np.flatnonzero(dash).tolist():
        end=now+h
        gap=now-last if last is not None and room[last]==room[now] and skull[last]==skull[now] else None
        last=now
        d=horizontal(int(keys[now]));out=dict(tick=now,horizon=h)
        if end>=len(x):
            yield dict(**out,excluded=['no_end'])
            continue
        samples=slice(now,end+1)
        # end is sensed before the next key, so keys [now,end) cause this displacement.
        between=slice(now+1,end)
        reasons=[]
        if not d:reasons.append('direction')
        if not applied[now] or not (held[now]&32):reasons.append('binding')
        if np.any(room[samples]!=room[now]) or np.any(m['roomAfter'][now:end]!=room[now]):reasons.append('room')
        if np.any(skull[samples]!=skull[now]):reasons.append('skull')
        if np.any(dash[between]):reasons.append('dash')
        if np.any(swap[now:end]):reasons.append('swap')
        if not np.all(clear[samples]):reasons.append('control')
        if reasons:
            yield dict(**out,excluded=reasons)
            continue
        prev=0
        for k in range(now-1,max(-1,now-4),-1):
            if room[k]!=room[now] or skull[k]!=skull[now]:break
            prev=horizontal(int(keys[k]))
            if prev:break
        turn=('same' if d==prev else 'reverse') if prev else 'none'
        signed=float(d*(x[end]-x[now]))
        velocity=float(d*(x[now]-x[now-1])) if now and room[now-1]==room[now] and skull[now-1]==skull[now] else None
        flip=any(horizontal(int(k))==-d for k in keys[between])
        hurt=bool(np.any(np.diff(m['taken'][samples])>0))
        hp=bool(np.any(np.diff(m['hp'][samples])<0))
        cd=m['dashCd']
        yield dict(**out,excluded=[],prior=turn,step=gap,direction=d,dx=signed,
                   result='along' if signed>=.25 else 'against' if signed<=-.25 else 'small',
                   enemies=bool(m['enemyCount'][now]>0),other=flip,hurt=hurt,hp_loss=hp,
                   clean=not (flip or hurt),skull=names[int(skull[now])],
                   velocity=velocity,cooldown=float(cd[now]),raised=bool(np.any(np.diff(cd[samples])>1.e-5)),
                   fixed=int(m['fixed'][end]-m['fixed'][now]),why=names[int(m['why'][now])])

def summarize(rows):
    data=defaultdict(Counter);extras=defaultdict(Counter);bad=Counter()
    for r in rows:
        if r['excluded']:
            bad.update(r['excluded']);bad['any']+=1
            continue
        group='combat' if r['enemies'] else 'empty'
        for sub in ['all']+(['clean'] if r['clean'] else []):
            for prev in [r['prior'],'total']:
                summary=data['/'.join([group,sub,prev])]
                summary['n']+=1;summary[r['result']]+=1
                for flag in ('hurt','other','hp_loss','raised','clean'):
                    if r[flag]:summary[flag]+=1
        if r['clean']:
            speed=r['velocity'];gap=r['step']
            axes={'skull':r['skull'],'gap':('absent' if gap is None else
                    '01-12' if gap<=12 else '13-24' if gap<=24 else '25-48' if gap<=48 else '49+'),
                  'pre':('na' if speed is None else 'reverse' if speed<-.001 else 'same' if speed>.001 else 'still'),
                  'cooldown':'set' if r['cooldown']>1.e-5 else 'zero',
                  'feedback':'rise' if r['raised'] else 'none','fixed':str(r['fixed']),
                  'class':r['why'].split(' ')[0]}
            for name,key in axes.items():
                cell=extras['/'.join([group,r['prior'],name,key])]
                cell['n']+=1;cell[r['result']]+=1
                if r['hp_loss']:cell['hp_loss']+=1
    return dict(n=len(rows),excluded=dict(bad),table=dict(data),details=dict(extras))

def lane(folder,proof):
    must(sha(folder/'actor.f64')==proof['meter'] and sha(folder/'actions.bin')==proof['actions'],'trajectory')
    m,hz,workers,names=load_actor(folder)
    buttons=np.fromfile(folder/'actions.bin',dtype='<i4')
    stats=inspect_updates(m,hz,buttons)
    must(len(buttons)==proof['n'] and workers==1 and stats['verified'],'controls')
    result={};primary=None
    for width in (6,3,12):
        sample=list(events(m,names,width));summary=summarize(sample)
        must(sum(x['n'] for k,x in summary['table'].items() if k.endswith('/all/total'))+
             summary['excluded'].get('any',0)==stats['dash_pressed'],'denominator')
        result[str(width)]=summary
        if width==6:primary=sample
    return dict(slot=proof['slot'],controls=len(buttons),versions={p:sha(folder/p) for p in
                ('actor.f64','actor.columns','actor.labels','actions.bin')},windows=result,primary=primary)

def run(name,studies):
    root=envroot('SKUL_EVIDENCE');dst=root/'核验'/(slug(name)+'_directions.json')
    must(len(studies)==len(set(studies)) and studies,'distinct')
    lanes=[];references={}
    for tag in studies:
        file=root/'核验'/(slug(tag)+'_rooms.json');s=read(file)
        must(s['qualified'] and len(s['lanes'])==s['width'],'verified process')
        references[tag]=sha(file)
        for p in s['lanes']:
            item=lane(root/'实验'/(tag+'_clients')/('slot%02d'%p['slot']),p)
            lanes.append(dict(batch=tag,**item))
            a=item['windows']['6']['table']
            print(tag,p['slot'],[(key,q.get('against',0),q['n'])for key,q in a.items()if key.startswith('combat/clean/')],flush=True)
    record=dict(program=sha(Path(__file__)),references=references,lanes=lanes,
        scope='Observational six-control signed foot displacement after a bound edge. A recognized edge is not a demonstrated dash. Paired direction observations within a game are dependent.')
    if dst.exists():must(read(dst)==record,'repeat')
    else:save(dst,record)
if __name__=='__main__':run(sys.argv[1],sys.argv[2:])
