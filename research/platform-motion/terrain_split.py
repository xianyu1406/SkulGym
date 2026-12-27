"""Do not use names, absolute positions or room order to judge structural overlap."""
from __future__ import annotations
import argparse,collections,csv,hashlib,json,math
from pathlib import Path

def key(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def scaled(x,scale):return int(round(x*scale))

def fingerprint(floors,scale=16):
    """Conservative about novelty: ignore hazards and special abilities in this key."""
    if not floors:return None
    xs=min(q[0]for q in floors);mx=max(q[1]for q in floors);ys=min(q[2]for q in floors)
    samples=[]
    for mirror in (False,True):
        normalized=[]
        for left,right,y,flag in floors:
            a,b=(mx-right,mx-left) if mirror else (left-xs,right-xs)
            normalized.append((scaled(a,scale),scaled(b,scale),scaled(y-ys,scale),flag&1))
        samples.append(tuple(sorted(set(normalized))))
    return key(min(samples))

def link(a,b,mode,scale=2):
    # Local two-support shapes may recur in otherwise unseen rooms.
    l,r,y,flag=a;x,u,z,other=b
    horizontal=abs((l+r-x-u)*.5)
    return key([mode,flag&1,other&1,*[scaled(t,scale)for t in (r-l,u-x,z-y,horizontal)]])

def analyze(folder,contact):
    raw=folder/'graph.tsv'
    with raw.open('rb')as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==contact['files']['graph.tsv']
    floors=collections.defaultdict(dict)
    with raw.open(encoding='utf-8-sig')as f:
        for q in csv.DictReader(f,delimiter='\t'):
            if q['kind']!='ground':continue
            k=int(q['room']),int(q['version'])
            deck=int(q['id'])
            assert deck not in floors[k]
            floors[k][deck]=(*[float(q[t])for t in ('left','right','y')],int(q['flags']))
    keys={k:(fingerprint(v.values()),fingerprint(v.values(),2)) for k,v in floors.items()}
    records=[]
    for e in contact['contacts']:
        k=e['room'],e['version']
        if k not in floors or e['source'] not in floors[k] or e['target'] not in floors[k]:
            records.append(dict(t=e['tick'],missing=True,reason='unbound or transient support'));continue
        f=floors[k]
        records.append(dict(t=e['tick'],room=k[0],layout=keys[k][0],coarse=keys[k][1],form=e['form'],
                       link=link(f[e['source']],f[e['target']],e['op']),motion=e['op'],end=e['end']))
    return records

def compare(train,runs,goal):
    # Labels signify only held-out exposures within this recorded study.
    train_rows=[z for t in train for z in runs[t]if not z.get('missing')]
    seen={k:{t[k]for t in train_rows}for k in ['layout','coarse','form','link']}
    result={}
    for tag in goal:
        got=[t for t in runs[tag]if not t.get('missing')]
        stats={}
        for k in seen:
            novel=[t for t in got if t[k]not in seen[k]]
            stats[k]=dict(unique=len(set(t[k]for t in got)),unique_outside=len(set(t[k]for t in novel)),n=len(novel),
                          landed=sum(t['end']in ('hit','returned','intermediate')for t in novel),
                          hit=sum(t['end']=='hit' for t in novel))
        result[tag]=dict(n=len(got),missing=len(runs[tag])-len(got),**stats)
    return dict(reference={k:len(v)for k,v in seen.items()},runs=result)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('summaries',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--training',nargs='+',required=True);p.add_argument('--probes',nargs='+',required=True)
    args=p.parse_args()
    assert set(args.training).isdisjoint(args.probes)
    def extract(tag):
        obs=json.loads((args.summaries/(tag+'.contacts.json')).read_bytes())
        assert obs['tag']==tag
        return analyze(args.root/tag/'play-0001',obs)
    observations={t:extract(t)for t in args.training+args.probes}
    result=compare(args.training,observations,args.probes)
    data=dict(metrics=result,reference=args.training,records=observations,
              scope="Relative to the supplied exposure list. Not a claim that pretrained weights never encountered a particular layout.")
    with args.out.open('x',encoding='utf8')as f:json.dump(data,f,indent=1,sort_keys=True)
    print('development',result['reference'])
    for k,t in result['runs'].items():
        print(k, t['n'],t['missing'],*(str(t[v]['unique_outside'])+'/'+str(t[v]['unique']) for v in ['layout','coarse','link','form']))
