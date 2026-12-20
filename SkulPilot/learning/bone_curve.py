"""Calibrate the distribution of gross shards by future awakening opportunities.
A run only contributes where the corresponding checkpoint was actually observed.
"""
from pathlib import Path
import sys,math,collections,json,argparse
import numpy as np
try:from orjson import loads
except ImportError:loads=json.loads
def rowset(p):
    inf=loads((p/'result.json').read_bytes())
    if inf['kind']!='dev' or not inf.get('audited') or inf.get('practice') or inf['request']['start']!=0 or inf['request']['difficulty'] not in (-1,10):return
    if not (p/'progress.jsonl').exists() or not (p/'audit.json').exists():return
    receipt=loads((p/'audit.json').read_bytes())
    if not receipt['valid']:return
    rooms={r[1]:r[2:]for r in receipt['rooms'] if r[2][-1:].isdigit()}
    places={};income=0;balance=0;observed={}
    for raw in (p/'progress.jsonl').read_bytes().splitlines():
        s=loads(raw);cost=s['bones']
        income+=max(0,cost-balance);balance=cost
        room=s['room']
        if room not in rooms or not s.get('map') or s['chapter']!=rooms[room][0]:continue
        chapter=int(s['chapter'][-1]);phase=(chapter-1)*2+min(1,s['stage'])
        if chapter>5 or phase>8:continue
        if chapter==5 and 'Entry' not in s['map']:continue
        if s['stage']<2:observed.setdefault(phase,income)
        if room not in places:places[room]=[phase,int(s['path']>=4 or s['stage']==2),income]
        else:places[room][2]=income
    dm=inf['request']['difficulty']
    magnet=1 if dm==10 and 'BoneParticleMagnetoscope' in (inf['last'].get('tech') or []) else 0
    for room,(phase,late,value) in places.items():
        if phase>=8:continue
        for sample,k in enumerate((1,3)):
            future=min(8,phase+k)
            if future in observed:
                yield dict(magnet=magnet,phase=phase,late=late,run=p.name,room=room,seed=inf['request']['seed'],horizon=sample,
                     earnings=max(0,observed[future]-value),trace=inf['trace'])
def estimate(rows):
    agg=collections.defaultdict(lambda:collections.defaultdict(list))
    for q in rows:
        m,p,l,h=[q[k]for k in ('magnet','phase','late','horizon')]
        for key in ((m,p,l,h),(m,p,-1,h),(-1,p,l,h),(-1,p,-1,h),(m,-1,-1,h),(-1,-1,-1,h)):
            agg[key][q['seed']].append(q['earnings'])
    def curve(key):
        data=agg[key]
        if not data:return [0]*12
        v=collections.Counter()
        for block in data.values():
            for size in block:v[size]+=1/(len(data)*len(block))
        result=[]
        for i in range(12):
            z=(i+.5)/12
            for b in sorted(v):
                z-=v[b]
                if z<=0:
                    result.append(b);break
        return result
    proposals={}
    for m in range(2):
        for p in range(8):
            for l in range(2):
                for h in range(2):
                    key=(m,p,l,h)
                    same=(m,p,-1,h)
                    base=(m,-1,-1,h)
                    direct=next((k for k in (key,(-1,p,l,h),same,(-1,p,-1,h),base) if len(agg[k])>=4),(-1,-1,-1,h))
                    alt=next((k for k in (same,(-1,p,-1,h),base) if len(agg[k])>=4),(-1,-1,-1,h))
                    far=base if len(agg[base])>=4 else (-1,-1,-1,h)
                    proposals[key]=dict(groups=len(agg[key]),draw=curve(direct),no_phase=curve(far),coarse=curve(alt))
    return proposals
def audit(rows):
    groups=sorted({q['seed']for q in rows})
    pred=collections.defaultdict(list)
    for seed in groups:
        estimator=estimate([q for q in rows if q['seed']!=seed])
        for q in rows:
            if q['seed']!=seed:continue
            m,p,l,h=[q[k] for k in ('magnet','phase','late','horizon')]
            point=estimator[m,p,l,h]
            z=[q['earnings']>=x for x in (10,30,60,100,130,160)]
            result=[]
            for option in ('no_phase','coarse','draw'):
                d=np.array(point[option])
                signals=np.array([np.mean(d>=x) for x in (10,30,60,100,130,160)])
                result.append(float(np.mean((signals-z)**2)))
            pred[m,h].append(result)
    return {str(k):dict(n=len(v),brier=np.mean(v,axis=0).tolist())for k,v in pred.items()}
def main():
    p=argparse.ArgumentParser();p.add_argument('runs',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();rows=[]
    for path in sorted(a.runs.glob('[dn]0[0-9][0-9]/result.json')):
        if int(path.parent.name[1:])>90:continue
        rows.extend(rowset(path.parent))
    print(len(rows),collections.Counter((r['magnet'],r['horizon'])for r in rows))
    by=estimate(rows);cv=audit(rows)
    for k,v in cv.items():print(k,v)
    for m in (0,1):
        print('magnet',m,[(d['groups'],round(np.mean(d['draw']))) for key,d in by.items()if key[0]==m and key[-1]==1])
    model=dict(draw=[n for group in sorted(by) for n in by[group]['draw']],seeds_by_bin=[v['groups']for k,v in sorted(by.items())])
    doc=dict(seeds=sorted({r['seed']for r in rows}),source={r['run']:r['trace']for r in rows},examples=len(rows),brier=cv)
    a.out.mkdir(exist_ok=True,parents=True)
    for name,t in [('income',model),('income_fit',doc)]:
        (a.out/(name+'.json')).write_text(json.dumps(t,indent=1,allow_nan=False),encoding='utf8')
if __name__=='__main__':main()

