"""Small portable signed-motion data set and a reproducible, offline report.

The full local game logs remain separate. A portable table retains exact
pre-action geometry and observed control windows without a game resource.
"""
from pathlib import Path
from collections import Counter
import csv
import hashlib
import json
import math
import sys

def require(p,why):
    if not p:raise ValueError(why)
def read(f):return json.loads(f.read_bytes())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def write(f,v):
    with f.open('x',encoding='utf-8',newline='\n')as w:
        w.write(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
def extract(source):
    origins={};samples=[];cases=[]
    def load(key):
        f=source/(key+'.json');origins[key]=sha(f)
        return read(f)
    for part,label in enumerate(('dash_explore27','dash_fresh27')):
        stage=load(label+'_directions')
        for j,lane in enumerate(stage['lanes']):
            group='castle' if 'castle' in lane['batch'] else 'mirror'
            columns=['tick','prior','dx','enemies','other','hurt']
            events=[];excluded=Counter()
            for z in lane['primary']:
                if z['excluded']:
                    excluded['any']+=1;excluded.update(z['excluded'])
                    continue
                events.append([z[k]for k in columns])
            require(len(events)+excluded['any']==lane['windows']['6']['n'],'denominator')
            require(dict(excluded)==lane['windows']['6']['excluded'],'excluded')
            samples.append(dict(split=part,group=group,run=j+1,columns=columns,events=events,excluded=dict(excluded)))
    prior=load('turndemo27_turn');matrix=load('turnmatrix27_turn')
    require(matrix['parent']['record']==origins['turndemo27_turn']and prior['program']==matrix['program'],'link')
    for k,s in matrix['cases'].items():
        require(s['comparable'] and prior['cases'][k]['pass_calibration'],'condition')
        for row in s['rows']:
            z=row['role'];a=row['outcome']
            require(row['checked'] and not row['additional'] and not row['mismatch'],'prefix')
            case=dict(scene=k,d=z['direction'],h=z['lead'],dash=z['dash'],t=z['t'],
                state={p:a['path'][p]for p in ('face','running','usable','evading','invulnerable','root','foot')},
                gain=a['change'],signed=a['displacement'])
            cases.append(case)
    return dict(schema=1,basis=origins,samples=samples,cases=cases)

def audit(data):
    require(data['schema']==1 and len(data['basis'])==4 and len(data['samples'])==12,'data')
    tests=Counter();lookup={}
    for case in data['cases']:
        c=case['scene'];d=case['d'];h=case['h'];b=case['dash']
        require(c in ('tree','hero')and d in (-1,1)and h in (0,1,2,3)and type(b)is bool,'cell')
        z=case['state'];key=(c,d,h,b)
        require(key not in lookup and set(z)=={'face','root','foot','usable','running','evading','invulnerable'},'case')
        require(all(len(v)==16 and all(math.isfinite(q)for q in v)for v in z.values()),'path')
        require(z['usable'][3]>0 and not z['running'][3],'initial')
        for signal in ('root','foot'):
            for i,t in enumerate((3,6,12)):
                distance=d*(z[signal][t+3]-z[signal][3])
                require(math.isclose(case['signed'][signal][i],distance,abs_tol=.000001),'projection')
        lookup[key]=case
        tests[c]+=1
    require(len(lookup)==32 and all(n==16 for n in tests.values()),'coverage')
    for (c,d,h,b),case in lookup.items():
        if not b:continue
        ref=lookup[c,d,h,False]
        require(case['t']==ref['t'] and all(path[:4]==ref['state'][k][:4]for k,path in case['state'].items()),'pair')
    counts={}
    for part in (0,1):
        block=[r for r in data['samples']if r['split']==part]
        require(sorted(r['run'] for r in block)==list(range(1,7)),'process count')
        out=dict(events=0,excluded=0,visible=0,kept=0)
        for category in ('same','reverse','none'):out[category]=dict(opposite=0,neutral=0,aligned=0,n=0)
        for r in block:
            require(r['columns']==['tick','prior','dx','enemies','other','hurt'],'format')
            dropped=r['excluded'].get('any',0);out['events']+=dropped;out['excluded']+=dropped
            last=-1
            for t,prior,dx,enemies,flip,hurt in r['events']:
                require(last<t and math.isfinite(dx)and prior in ('same','reverse','none'),'event')
                last=t;out['events']+=1
                if not enemies:continue
                out['visible']+=1
                if flip or hurt:continue
                out['kept']+=1
                group=out[prior];group['n']+=1
                group['opposite' if dx<=-.25 else 'aligned' if dx>=.25 else 'neutral']+=1
        counts[str(part)]=out
    return counts

def table(data,file):
    with file.open('x',encoding='utf-8',newline='')as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['scene','step','direction','lead','dash','offset','key_x','key_dash','face','running','evasion',
                    'invulnerable','available','x','foot_x','dx','foot_dx'])
        for row in sorted(data['cases'],key=lambda r:(r['scene'],r['d'],r['h'],r['dash'])):
            a=row['state']
            for i in range(16):
                off=i-3
                w.writerow([row['scene'],row['t'],row['d'],row['h'],int(row['dash']),off,
                  row['d']if -row['h']<=off<=0 else 0,int(off==0 and row['dash']),
                  *[a[k][i]for k in ('face','running','evading','invulnerable','usable','root','foot')],
                  a['root'][i]-a['root'][3],a['foot'][i]-a['foot'][3]])
def build(source,target):
    data=read(source);stats=audit(data)
    slim=dict(stats=stats,cases=data['cases'],proof=sha(source))
    html=Path(__file__).with_name('dash_report.html.in').read_text('utf8')
    require(html.count('__LOCAL_DATA__')==1,'template')
    js=json.dumps(slim,sort_keys=True,separators=(',',':')).replace('<','\\u003c')
    target.mkdir()
    result=target/'dashboard.html'
    with result.open('x',encoding='utf8',newline='\n')as w:w.write(html.replace('__LOCAL_DATA__',js))
    table(data,target/'motion.csv');write(target/'counts.json',stats)
    print('VERIFIED',sha(result),len(data['cases']),sum(x['events'] for x in stats.values()))
if __name__=='__main__':
    if sys.argv[1]=='extract':write(Path(sys.argv[3]),extract(Path(sys.argv[2])))
    elif sys.argv[1]=='build':build(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise SystemExit('Usage: dash_report.py extract evidence data.json | build data.json new-directory')
