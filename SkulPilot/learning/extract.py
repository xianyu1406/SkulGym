"""Deterministic extraction from historical, unmodified SkulGym telemetry.
All inputs to the model are observable at prediction time. Observation t is labelled at t+10.
"""
from __future__ import annotations
from pathlib import Path
import argparse,concurrent.futures,collections,gzip,json,math,sys,hashlib,os
os.environ['OMP_NUM_THREADS']='1'
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
try:
    from orjson import loads
except ImportError:
    from json import loads

CASES=('n14dj/0000','n14al/0000','n14aw/0000','n13t/0001','n13i/0001','n14ca/0000','n13z/0000','n13b/0002','n14bd/0000','n13g/0001','n12c/0002','n14au/0000')
FEATURES=['in_air','up_speed','abs_walk','near_wall','action_busy','jump_used',
          'orb_min','orb_future','orb_eta','orb_count','orb_approach',
          'threat_density','nearby_count','advancing','phase','swing_near','targeting','rush_near',
          'hazard_x','hazard_y','boss','enemy_total','fastest','ranged','relative_height',
          'attacker2','attacker3','swing_phase','crowding','crossfire','hitstop','falling']
def limit(v):return min(1.,max(0.,v))
def features(s):
    px=s['footX'];py=s['footY']+s['bodyHeight']*.5
    w=s['halfWidth'];h=s['bodyHeight']*.5
    vx=s['vx']/60;vy=s['vy']/60
    ox=s['x']-px;oy=s['y']-py
    r=[int(not s['grounded']),max(-1,min(s['vy']/15,1)),limit(abs(s['vx'])/8),int(s['wallLeft'] or s['wallRight']),int(s['actionType'] in ('Skill','BasicAttack','JumpAttack','Swap')),int(s['airJumpCount']>0)]
    v=s['projectiles'];closest=6;future=6;eta=16;count=0;closing=0;cross=0
    for j in range(0,len(v),6):
        x,y=v[j]+ox,v[j+1]+oy
        if abs(x)>12 or abs(y)>10:continue
        dx=v[j+2]-vx;dy=v[j+3]-vy
        radius=min(.94,max(.11,v[j+4]*.74))
        d=math.hypot(max(0,abs(x)-w),max(0,abs(y)-h))-radius
        if d<5:
            count+=1;cross|=1 if x<0 else 2
        closest=min(closest,d)
        t=min(14,max(0,-(x*dx+y*dy)/(.000001+dx*dx+dy*dy)))
        miss=math.hypot(max(0,abs(x+t*dx)-w),max(0,abs(y+t*dy)-h))-radius
        if miss<future:
            future=miss;eta=t
        closing=max(closing,(d-miss)/5)
    r.extend((limit(1-closest/6),limit(1-future/3),limit(1-eta/16),limit(count/5),limit(closing)))
    e=s['enemies'];b=s.get('enemyBoxes') or []
    density=near=advance=phase=strike=target=rush=rx=ry=boss=speed=ranged=height=swing=crowd=frozen=0
    first=second=third=0
    for i in range(len(e)//13):
        k=13*i
        if e[k+4]<.01 or int(e[k+7]) in (5,7):continue
        x=e[k]+ox;y=e[k+1]+oy+e[k+9]*.5;hw=e[k+8]*.5;hh=e[k+9]*.5
        if i*4+3<len(b) and b[4*i+2]-b[4*i]>.05:
            x=(b[4*i]+b[4*i+2])*.5-px;y=(b[4*i+1]+b[4*i+3])*.5-py
        dx=max(0,abs(x)-hw-w);dy=max(0,abs(y)-hh-h)
        dist=math.hypot(dx,dy)
        loc=limit(1-dist/7)
        if loc>0:
            near+=1;density+=loc
        if dist<1.15:crowd+=1
        if dist>13:continue
        clip=(s['enemyMotionClips'][i] or '').lower()
        hit=any(k in clip for k in ('attack','shoot','charge','cast','dash','throw','swing','slam','fire','punch','slash','strike','skill','rush','smash','bomb','leap','sweep','jump'))
        stage=limit(e[k+10] or 0.)  # same finite-clock fallback as the game observer
        nx=limit(1-dx/6);ny=limit(1-dy/2.3)
        facing=x*e[k+6]<=0
        app=limit(-math.copysign(1,x)*e[k+2]/12)
        power=nx*ny*(1 if hit else .25)*(.9 if facing else .57)*(1 if e[k+11]==0 else .25)
        if power>first:
            third,second,first=second,first,power;phase=stage;rx=nx;ry=ny;height=max(-1,min(1,y/4))
        elif power>second:third,second=second,power
        elif power>third:third=power
        advance=max(advance,loc*app)
        speed=max(speed,loc*limit(math.hypot(e[k+2],e[k+3])/15))
        if hit:
            strike=max(strike,loc)
            target=max(target,nx*ny*(1 if facing else .25))
            rush=max(rush,ny*app*limit(1-dx/10))
            swing=max(swing,nx*ny*(1-abs(.5-stage)*2))
            ranged+=int(dist>3)
        if int(e[k+7]) in (2,3):boss=1
        if e[k+11]:frozen=max(frozen,loc)
    r.extend((limit(density/4),limit(near/6),advance,phase,strike,target,rush,rx,ry,boss,limit(len(e)/130),speed,limit(ranged/3),height,second,third,swing,limit(crowd/3),int(cross==3),frozen,limit(-s['vy']/14)))
    return r
def extract(args):
    home,out,case=args
    p=Path(home)/'reports-normal/runs'/(case+'.jsonl.gz')
    output=Path(out)/(case.replace('/','_')+'.npz')
    if output.exists():return str(output.name)+' cached'
    rows=[];events=collections.deque();bars=[];drop=collections.Counter()
    seen=set();seed=None;nframes=0;last=-1
    with gzip.open(p,'rb') as f:
        for line in f:
            record=loads(line)
            s=record.get('state')
            if not s or 'enemies' not in s:continue
            frame=s['frame'];nframes+=1
            if seed is None:seed=s['seed']
            if last>=frame:continue
            last=frame
            if frame%21==0 and s.get('items') is not None:
                key=(s['chapter'],s['room'],tuple(s.get('items') or []),s.get('essence') or '')
                if key not in seen:
                    seen.add(key);bars.append([*key,s['hp'],s['maxHp'],s.get('gold',0)])
                for name in (s.get('objectNames') or []):
                    q=name.split('/')
                    if len(q)>=2 and q[0]=='DroppedGear':
                        index=(s['room'],q[1])
                        if index not in seen:
                            seen.add(index);drop[q[1]]+=1
            while events and events[0][0]+10<=frame:
                t,room,init,feat,chapter=events.popleft()
                if room!=s['room'] or t+10!=frame:continue
                loss=max(0,s['taken']-init)
                rows.append(feat+[float(loss>.25),loss,t,chapter])
            if frame%3 or s.get('blocked') or s.get('dialogue') or not (s['enemies'] or s['projectiles']) or s['hp']<=0:continue
            if s['invulnerability'] or s['evasion']:continue
            chapter=int(s['chapter'][-1]) if s['chapter'][-1:].isdigit() else 0
            events.append((frame,s['room'],s['taken'],features(s),chapter))
    a=np.asarray(rows,dtype=np.float32)
    assert a.ndim==2 and a.shape[1]==len(FEATURES)+4 and np.isfinite(a).all(),case
    np.savez_compressed(output,x=a[:,:-4],y=a[:,-4],loss=a[:,-3],t=a[:,-2].astype('int32'),chapter=a[:,-1].astype('int8'),seed=seed)
    with p.open('rb') as src:digest=hashlib.file_digest(src,'sha256').hexdigest()
    meta=dict(record=case,sha256=digest,seed=seed,observations=nframes,examples=len(a),hits=int(a[:,-4].sum()),displayed=dict(drop),builds=bars)
    output.with_suffix('.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf8')
    return f'{case} seed={seed} n={nframes} x={len(rows)} positives={meta["hits"]}'
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('history',type=Path);ap.add_argument('out',type=Path)
    ap.add_argument('--workers',type=int,default=3)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
        pending=[pool.submit(extract,(args.history,args.out,c)) for c in CASES]
        for job in concurrent.futures.as_completed(pending):
            try:print(job.result(),flush=True)
            except Exception as error:
                import traceback;traceback.print_exc();print(type(error).__name__,str(error),flush=True)
    print('done',flush=True)
if __name__=='__main__':main()
