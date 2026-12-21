"""Recompute the passive navigation diagnostic from immutable 60-tick state grids."""
from motion_core import *
import json,os,gzip,hashlib,sys
from pathlib import Path
from collections import defaultdict,Counter
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def build(d):
    f=d/'registry.json';roster=read(f);cfg=read(d/'motion_audit.json')
    require(sha(d/'motion_audit.json')==roster['plan'],'plan')
    grid=d/'原始网格'
    if not grid.exists():grid=d.parent/'原始网格'
    times=[cfg['horizon'],*cfg['sensitivity']];events={k:[]for k in times};keys=set();armids=set()
    groups=defaultdict(list)
    for q in roster['rows']:
        name=q['name'];test=grid/(name+'.npz')
        require(test.resolve().is_relative_to(grid.resolve()) and sha(test)==q['projection'],'input binding')
        scope='historical'if roster['stage']=='historical'else ('index'if q['case']==cfg['index']else'other')if roster['stage']=='validation'else 'first'if q['case']in cfg['pilot']else'held'
        pair=scope,q['arm_code']
        require((pair,q['case'])not in keys,'duplicate trial')
        keys.add((pair,q['case']));groups[pair].append(q['case'])
        with np.load(test,allow_pickle=False)as z:trial={k:z[k]for k in z.files}
        require(len(trial['t'])==q['expected']and trial['t'][-1]==q['frames']and int(trial['valid'].sum())==q['available'],'sample identity')
        for t in times:
            for event in outcomes(trial,cfg,t):
                event.update(unit=q['case'],name=name,arm=q['arm_code'],scope=scope)
                events[t].append(event)
    summary={}
    for (scope,arm),v in sorted(groups.items()):
        by={}
        for h in times:
            cohort=[q for q in events[h]if q['arm']==arm and q['scope']==scope]
            by[str(h)]=grouped(cohort)
        summary[scope+'/'+arm]=dict(units=len(v),windows=by)
    baseline=events[cfg['horizon']]
    return dict(groups=summary,records=len(keys),stage=roster['stage'],trial_sha=sha(f),windows=len(baseline)),baseline
def save(d,name,value):
    p=d/name
    if not p.exists():p.write_text(json.dumps(value,sort_keys=True,allow_nan=False,ensure_ascii=False,indent=1)+'\n',encoding='utf8',newline='\n')
    require(read(p)==value,'summary changed')
def run(d):
    metrics,events=build(d)
    save(d,'运动汇总.json',metrics)
    body=''.join(json.dumps(v,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n'for v in events).encode('utf8')
    path=d/'采样锚点.jsonl.gz'
    if not path.exists():path.write_bytes(gzip.compress(body,mtime=0,compresslevel=7))
    require(gzip.decompress(path.read_bytes())==body,'exposure table')
    for k,v in metrics['groups'].items():
        z=v['windows']['180'];m=z['low']
        print(k,v['units'],'low-response:',m['n'],'in',m['units'],'worlds',m['positive'],'positive of',m['known'],'remaining',m['remaining'],'paired',z['paired']['n'])
    print('PASS',metrics['stage'],metrics['records'],metrics['windows'],flush=True)
if __name__=='__main__':
    tests();run(Path(__file__).resolve().parent)

