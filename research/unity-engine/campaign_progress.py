"""Offline continuity and resource accounting for a sequence of native campaigns.
No game asset, user save, future hint or agent history is read by the active game.
"""
from __future__ import annotations
from pathlib import Path
from collections import Counter
import json,math,sys,hashlib
def read(p):return json.loads(p.read_bytes())
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(ok,why):
    if not ok:raise ValueError(why)
def checkpoint(w):
    return dict(tutorial=w['tutorial'],normal=w['normalEnding'],wins=w['mirrorWins'],defeats=w['defeats'],
        rescues=w['rescued'],gear=len(w['unlocked']),witch=sum(w['witch']),quartz=w['darkQuartz'],continued=w['continued'])
def combine(doc):
    check(doc['schema']=='native-objectives/v1' and doc['sessions'],'format')
    trips=0;frames=0;started=0;changes=0;totals=Counter();causes=Counter();seen=set()
    previous=None;prior_file=None;made=[];released=[];by_step=[]
    for seq,s in enumerate(doc['sessions'],1):
        check(s['index']==seq and s['episodes']and s['goal']==doc['goal']and s['player']==doc['player'],'scope')
        check(s['input']==prior_file and len(s['guards'])==len(s['episodes'])*2+1,'continuation')
        for g in s['guards']:
            check(all(g[k]>0 and math.isfinite(g[k])for k in ('seconds','cpu','peak')),'watch')
            started+=1;totals['cpu']+=g['cpu'];totals['elapsed']+=g['seconds'];totals['peak']=max(totals['peak'],g['peak'])
        for i,t in enumerate(s['episodes'],1):
            a,b=t['initial'],t['fresh'];trips+=1
            if trips==1:
                check(not a['tutorial']and not a['normal']and not a['continued']and
                     not any(a[k]for k in ['witch','gear','rescues','wins','defeats','quartz']),'blank start')
            else:check(previous==a,'unreconciled handoff')
            check(t['verified']and t['step']==i and t['episode']not in seen,'receipt')
            check(t['difficulty']==-1 and 0<=b['rescues']<=15 and (a['rescues']&b['rescues'])==a['rescues']and
                  b['witch']>=a['witch']and b['gear']>=a['gear']and not(a['normal']and not b['normal']),'growth')
            check((t['met']==(b['normal']and b['rescues']==15))and not (previous and previous['normal']and previous['rescues']==15),'task')
            positions=t['samples'];last=-1;rooms=[];sweeps=0;falls=0;cost=None
            for tick,phase,room,hp,maximum,taken,damage,rescue,bosses in positions:
                check(type(tick)is int and tick>=0 and tick>last and (tick==0 or tick-last<=360) and
                      phase in ('','Castle','Tutorial','Chapter1','Chapter2','Chapter3','Chapter4','Chapter5','Chapter6')and
                      all(math.isfinite(z)for z in (hp,maximum,taken,damage)) and hp>=0 and maximum>=0 and
                      0<=rescue<=15 and room>=0 and bosses>=0,'telemetry')
                if cost is not None:
                    sweeps+=max(0,taken-cost);falls+=max(0,cost-taken)
                cost=taken;last=tick
                if phase.startswith('Chapter')and (not rooms or rooms[-1][0]!=phase):rooms.append((phase,tick))
            check(positions[0][0]==0 and positions[-1][0]==t['n']and len(positions)==1+math.ceil(t['n']/360),'coverage')
            check(math.isclose(sweeps+positions[0][5]-falls,positions[-1][5],abs_tol=.002),'counter reconciliation')
            check(t['terminal']in ('victory','death','paused','stalled'),'status')
            if t['terminal']=='death':check(positions[-1][3]==0 and b['defeats']>a['defeats'],'defeat')
            if t['terminal']=='victory':check(positions[-1][3]>0 and b['normal']and t['event'],'ending')
            for q in range(4):
                mask=1<<q
                if b['rescues']&mask and not(a['rescues']&mask):
                    released.append(dict(run=trips,person=q,first=next((v[0]for v in positions if v[7]&mask),None)))
            check(len(t['new_gear'])==b['gear']-a['gear'],'new items')
            if t['new_gear']:made.append(dict(run=trips,quantity=len(t['new_gear'])))
            frames+=t['n'];changes+=b['witch']-a['witch'];causes[t['terminal']]+=1;seen.add(t['episode'])
            by_step.append(dict(chapters=[list(v)for v in rooms],counter_rises=round(sweeps,3),counter_falls=round(falls,3),
                health_start=positions[0][3],health_end=positions[-1][3]))
            previous=b;prior_file=t['checkpoint']
    return dict(controllers=len(doc['sessions']),launches=started,plays=trips,controls=frames,levels=changes,
        outcomes=dict(causes),cost=dict(totals),rescues=released,items=made,last=previous,progress=by_step,
        met=bool(previous['normal']and previous['rescues']==15))
def validate(x):
    v=combine(x);check(v==x['summary'],'same rollup');return v
def assemble(work,specs):
    doc=dict(schema='native-objectives/v1',sessions=[],scope='One native progression. Separate launches may receive only the reopened game copy and the same objective, with the controller version fixed. All attempts and interruptions are retained. Samples are at most 360 actions apart. Health is not continuous; zero values during loading are not automatically deaths.')
    for j,(k,d)in enumerate(specs,1):
        area=work/k;proof=read(d);r=read(area/'report.json');ref=read(area/'goal.json')
        check(r['goal_met']==proof['met']and proof['source']==digest(area/'report.json')and proof['tag']==k and
              ref['clear']==-1 and ref['rescue']==15 and ref['equipment']=='curated','objective')
        profile=read(d.parent/'profile.json')
        source=profile['actors']['bin/SkulGym.dll'];goal=digest(area/'goal.json')
        doc.setdefault('goal',goal);doc.setdefault('player',source)
        before=read(area/'initial/observed.json')
        root=area/'opening.dat'
        s=dict(index=j,goal=goal,player=source,input=digest(root)if root.is_file()else None,review=digest(d),
             guards=[dict(seconds=g['elapsed'],cpu=g['cpu'],peak=g['peak'])for g in proof['guards']],episodes=[])
        for i,(row,witness)in enumerate(zip(r['runs'],proof['attempts'],strict=True),1):
            step=area/('play-%04d'%i);echo=area/('reopen-%04d'%i)
            q=read(step/'episode.json');fresh=read(echo/'observed.json')
            check(row['verified']and witness['source']==digest(step/'episode.json')and
                witness['checkpoint']==digest(step/'native-slot/checkpoint.dat')==digest(echo/'native-slot/source.dat')and
                witness['reopened']==digest(echo/'observed.json')and read(step/'departure.json')['current']==before,
                'original file linkage')
            positions=[]
            for raw in (step/'progress.jsonl').read_bytes().splitlines():
                x=json.loads(raw)
                positions.append([x[key]for key in ('frame','chapter','room','hp','maxHp','taken','damage','rescued','bossKills')])
            check(row['status']==q['status']==witness['terminal'] and q['end']['frame']==positions[-1][0],'command length')
            check(set(before['unlocked'])<=set(fresh['unlocked']),'inventory loss')
            deltas=sorted(hashlib.sha256(k.encode()).hexdigest()for k in set(fresh['unlocked'])-set(before['unlocked']))
            s['episodes'].append(dict(step=i,initial=checkpoint(before),fresh=checkpoint(fresh),event=q['encounter']['confirmed'],
                terminal=row['status'],n=q['end']['frame'],difficulty=row['difficulty'],verified=row['verified'],
                episode=witness['source'],checkpoint=witness['checkpoint'],reopened=witness['reopened'],new_gear=deltas,
                met=row['assessment']['goal_met'],sample_id=digest(step/'progress.jsonl'),samples=positions))
            before=fresh
        doc['sessions'].append(s)
    doc['summary']=combine(doc);return doc
if __name__=='__main__':
    t=validate(read(Path(sys.argv[1])))
    print({k:v for k,v in t.items()if k not in ('progress','cost')})
