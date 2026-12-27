"""Reduce native movement observations to a portable chart.

Each plot is one selected objective after the final observed inventory reversal,
or after the first chest use if no reversal was recorded. No generated motion.
"""
import sys
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter

def digest(file):
    with file.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(path):return json.loads(path.read_bytes())
def ensure(condition,reason):
    if not condition:raise ValueError(reason)
def log(p):
    with p.open('rt',encoding='utf-8-sig',newline='')as f:yield from csv.DictReader(f,delimiter='\t')
def reduce_one(r,root):
    k=r['label'];a=r['activity'];p=root/'原生轨迹27'/k/'play-0001'
    for name in ('steering.tsv','graph.tsv'):
        ensure(digest(p/name)==r['reports'][name],'geometry evidence')
    n=a['room'];start=next(h['t']for h in a['intentions']if h['name']=='BossChest')
    if a['swaps']:start=max(start,a['swaps'][-1]['t'])
    end=a['first_next']or r['controls']
    actions=[z for z in a['interaction'] if start<=z['t']<end and z['why']=='use story']
    stop=actions[0]['t']if actions else end
    travel=[z for z in log(p/'steering.tsv') if int(z['room'])==n and z['requested']=='1'and
        z['why'].startswith('story ')and start<=int(z['tick'])<=stop]
    ensure(travel,'no observation')
    versions=Counter(int(t['version'])for t in travel);version=versions.most_common(1)[0][0]
    refs=[t for t in travel if int(t['version'])==version]
    floors=[[int(v['id']),float(v['left']),float(v['right']),float(v['y'])] for v in log(p/'graph.tsv')
        if int(v['room'])==n and int(v['version'])==version and v['kind']=='ground']
    ensure(floors and len({q[0]for q in floors})==len(floors),'unique floor')
    points=[[int(t['tick']),float(t['x']),float(t['y']),int(t['ground']),int(t['from']),int(t['mask'])]
            for t in refs]
    contact=None if not actions else [actions[0][f]for f in ('t','x','y')]
    goal=[float(refs[-1]['goalX']),float(refs[-1]['goalY'])]
    return dict(code=r['code'],program=r['program'],quotes=sorted({q['item']for q in a['quotes'] if q['t']<=start}),
        asks=a['attempts'],flips=[t['t']for t in a['swaps']],hits=a['alternations'],
        summary=dict(first_next=a['first_next'],advanced=a['advanced'],approach=a['trace_requests'],
                      focus=a['focused_travel'],air=a['airborne_focused'],status=r['status'],duration=r['clock']['active_seconds']),
        passage=contact,target=goal,ground=floors,points=points,excluded=len(travel)-len(points),
        end=r['controls'],first=start,choice=next((x['advantage']for x in a['quotes']if '|EvilEye|' in x['item']),None))

def extract(root):
    f=root/'gate_compare27_8.json';data=read(f)
    return dict(schema=1,proof=digest(f),rows=[reduce_one(r,root)for r in data['rows']])
def compute(data):
    ensure(data['schema']==1 and len(data['proof'])==64,'format')
    labels=[x['code']for x in data['rows']]
    ensure(sorted(labels)==sorted(t+s for t in 'ABCD'for s in 'ab'),'complete')
    out=[]
    for x in data['rows']:
        v=x['summary'];q=x['points'];p=x['passage']
        ensure(len(q)>0 and all(a[0]<b[0]for a,b in zip(q,q[1:]))and
               all(x['first']<=a[0]<x['end'] and a[3] in (0,1) for a in q),'indices')
        ensure(0<=x['hits']<=len(x['flips']) and v['approach']>=len(q) and
                v['air']<=v['focus']<=v['approach'],'counts')
        if p:ensure(q[-1][0]<=p[0]<x['end'],'actuation')
        ground=[]
        for a in q:
            if a[3] and a[4]>=0 and(not ground or ground[-1]!=a[4]):ground.append(a[4])
        loops=sum(a==c and a!=b for a,b,c in zip(ground,ground[1:],ground[2:]))
        out.append(dict(trial=x['code'],presses=x['asks'],changes=len(x['flips']),reversals=x['hits'],
            observations=len(q),focus=v['focus'],backtracks=loops,contact_tick=p[0]if p else None,first_next=v['first_next'],
            next_chapter=v['advanced'],controls=x['end'],terminal=v['status']))
    return out
def render(data,results):
    p=Path(__file__).with_name('route_view.html.in')
    raw=p.read_text('utf8');ensure(raw.count('__EVENTS__')==1,'page')
    doc=json.dumps(dict(trials=data['rows'],statistics=results),ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':'))
    return raw.replace('__EVENTS__',doc.replace('<','\\u003c'))
def main(args):
    if args[0]=='extract':
        x=extract(Path(args[1]));compute(x)
        with Path(args[2]).open('x',encoding='utf-8',newline='\n')as f:json.dump(x,f,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    elif args[0]=='create':
        p=Path(args[2]);x=read(Path(args[1]));rows=compute(x);html=render(x,rows)
        p.mkdir()
        with(p/'cases.csv').open('x',encoding='utf-8',newline='')as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
        with(p/'dashboard.html').open('x',encoding='utf-8',newline='\n')as f:f.write(html)
        print('VERIFIED',len(rows),digest(p/'dashboard.html'))
    else:raise SystemExit('extract | create')
if __name__=='__main__':main(sys.argv[1:])
