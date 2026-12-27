"""Supplement stable-point cycles with moving demand on one observed support.

This identifies repeated motion in a direction requested by the controller.
It does not assert identity of a moving actor or infer intention from names.
"""
from pathlib import Path
import argparse,csv,json,hashlib,math
from support_transfers import derive,sha

def analyze(folder,contact):
    with (folder/'steering.tsv').open(encoding='utf-8-sig')as f:
        ticks={int(x['tick']):x for x in csv.DictReader(f,delimiter='\t')}
    evidence=derive(folder,contact)
    transfers=evidence['measured']
    sequences=[];seq=None;probes=[]
    for r in transfers:
        start=r['tick'];end=start+r['age'];g=r['goal']
        if r['tick']in evidence['impulses']:
            # Record both the pre-contact and first airborne plan.
            first=ticks[start];after=ticks.get(start+1,{})
            eligible=(after.get("room")==first["room"]and after.get("version")==first["version"]and
                after.get('requested')=='1'and after.get('ground')=='0'and after.get('head')==first['head']and
                after.get('held')==first['mask']and after.get('sampled')=='262143')
            planned=int(after['target'])if eligible else -1
            probes.append(dict(start=start,source=r['source'],arrival=r['observed'],room=r['room'],
                prior=r['target'],after=planned,goal=g,switched=r['switched'],outside=r['other_input'],
                bumps=r['bump_ticks'],known=r['observed']>=0 and planned>=0,
                elapsed=r['age'],solver=int(after.get('launchModel',0)),fit=int(after.get('learnedImpulse',0))))
        if (r['observed']<0 or r['other_input'] or g<0 or r['source']==r['observed']):
            seq=None;continue
        def consistent(i,j):
            if j-i>5000:return False
            seed=ticks[start]
            for t in range(i,j):
                z=ticks.get(t)
                if z is None or z['requested']!='1'or z['inputLock']!='0'or z['actorReady']!='1':return False
                if z['sampled']!='262143' or (int(z['mask'])&~(1|2|8|16|32)):return False
                if any(z[f]!=seed[f]for f in ('room','version','head','to','kills')):return False
            return True
        if not consistent(start,end):seq=None;continue
        if seq is None or seq['path'][-1]!=r['source']or not consistent(seq['stop'],start):
            seq=dict(room=r['room'],goal=g,who=r['form'],path=[r['source']],start=start,stop=start,points=[],circuits=[])
            sequences.append(seq)
        # Revisits involving the goal surface itself can be intentional.
        if r['observed']in seq['path'] and g not in seq['path']:
            j=len(seq['path'])-1-seq['path'][::-1].index(r['observed'])
            begin=seq["points"][j]
            q=ticks[begin];z=ticks[end]
            seq["circuits"].append(dict(begin=begin,end=end,
                dx=abs(float(z['x'])-float(q['x'])),dy=abs(float(z['y'])-float(q['y'])),
                legs=len(seq['path'])-j,loss=float(z['damageTaken'])-float(q['damageTaken'])))
        seq['path'].append(r['observed']);seq['points'].append(start);seq['stop']=end
    loops=[s for s in sequences if s['circuits']]
    windows=set();repeats=set()
    for x in loops:
        small=[j for j in x['circuits'] if math.hypot(j['dx'],j['dy'])<=1.25]
        for q in x['circuits']:windows.update(range(q['begin'],q['end']))
        if len(small)>=2:
            for q in small:repeats.update(range(q['begin'],q['end']))
    match=[q for q in probes if q['known']]
    return dict(tag=evidence['tag'],scope='Same destination support without other commands, aligned contacts, no kill and no intervening goal support',
       flights=probes,support_cycles=loops,summary=dict(contacts=len(transfers),air_plans=len(match),
        chosen=sum(y['solver']==1 for y in probes),contact_hit=sum(y['after']==y['arrival']for y in match),
        upon_contact=sum(y['prior']==y['arrival']for y in match),ceiling=sum(y['bumps']>0 for y in match),
        loops=sum(len(s['circuits'])for s in loops),coverage=len(windows),repeated=len(repeats),fixed_repeated=evidence['cycles']['repeated_controls']))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('observations',type=Path);p.add_argument('out',type=Path)
    p.add_argument('labels',nargs='+')
    a=p.parse_args();runs=[]
    for k in a.labels:
        ev=json.loads((a.observations/(k+'.contacts.json')).read_bytes())
        if ev['tag']!=k:raise ValueError('label')
        info=analyze(a.root/k/'play-0001',ev)
        print(k,info['summary']);runs.append(info)
    with a.out.open('x',encoding='utf8')as f:json.dump(dict(runs=runs,analysis=sha(Path(__file__))),f,sort_keys=True,indent=1,allow_nan=False)
if __name__=='__main__':main()
