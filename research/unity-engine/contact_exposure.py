"""Describe actions before sampled contacts without inferring a safe dodge window."""
from __future__ import annotations
from collections import Counter
from pathlib import Path
import argparse,gzip,json,struct,hashlib
import numpy as np
from actor_review import load_actor

def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()

def fold(data):
    result=[]
    for text in data or []:
        cols=text.split('|')
        if len(cols)<7:raise ValueError('unrecognized callback')
        result.append(dict(who=cols[0],object=cols[3],amount=float(cols[-2]),flag=cols[-1]))
    return result

def before(a,labels,t,span=48):
    # The sampled state is read before input t. Never use the response
    # selected on the same row to explain a damage event already seen.
    candidates=[]
    for i in range(t-1,max(-1,t-span-1),-1):
        if a['room'][i]!=a['room'][t]:break
        key=int(a['requested'][i])
        if key&32 and (i==0 or not (int(a['requested'][i-1])&32)):
            candidates.append(i)
    if not candidates:return None
    i=candidates[0]
    return dict(button=i,gap=t-i,mask=int(a['requested'][i]),readback=int(a['held'][i])==int(a['requested'][i])and int(a['sampled'][i])==262143,
        same_avatar=bool(np.all(a['skull'][i:t+1]==a['skull'][t])),why=labels[a['why'][i]],
        x=float(a['footX'][i]),y=float(a['footY'][i]),dx=float(a['footX'][t]-a['footX'][i]),
        dy=float(a['footY'][t]-a['footY'][i]),previous_commands=len(candidates),
        visible_flag_before=bool(np.any(a['invulnerable'][i:t])),cooldown_before=float(a['dashCd'][i]))

def sample(folder):
    a,hz,_,labels=load_actor(folder);n=len(a['tick'])
    buttons=np.fromfile(folder/'actions.bin',dtype='<u4')
    if not np.array_equal(a['tick'],np.arange(n))or not np.array_equal(buttons,a['requested']):raise ValueError("commands")
    ds=np.diff(a['taken'],prepend=a['taken'][0])
    if np.any(ds<0):raise ValueError('cumulative counter reset')
    items=[];seen=set()
    with gzip.open(folder/'states.jsonl.gz','rb')as stream:
        for z in map(json.loads,stream):
            if not z.get('hits'):continue
            t=z['frame']
            if not 0<=t<n or t in seen:raise ValueError('callback boundaries')
            if abs(a['taken'][t]-z['taken'])>.02 or int(a['room'][t])!=z['room']:raise ValueError('state mismatch')
            seen.add(t);events=fold(z['hits'])
            items.append(dict(t=t,room=z['room'],chapter=z['chapter'],hp=z['hp'],shield=z['shield'],
                avatar=z['skull'],reason=z['why'],events=events,damage_increment=float(ds[t]),
                preceding=before(a,labels,t)))
    known=[x for x in items if x["preceding"]]
    return dict(total=n,reads=len(items),positive=sum(x['damage_increment']>0 for x in items),
          unpaired_positive=int(np.count_nonzero(ds>0))-sum(x['damage_increment']>0 for x in items),
          prior_dash=len(known),acknowledged=sum(x['preceding']['readback']for x in known),
          positive_after=sum(x['damage_increment']>0 for x in known),
          post_status=dict(room=int(a['room'][-1]),hp=float(a['hp'][-1]),taken=float(a['taken'][-1])),
          samples=items,source={k:digest(folder/k)for k in ('actions.bin','actor.f64','actor.labels','states.jsonl.gz','actor.columns')})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('study');p.add_argument('output',type=Path)
    args=p.parse_args();tag=args.study
    if not tag.isascii()or not tag.replace('_','').isalnum():p.error("study")
    metadata=args.root/'work'/(tag+'.json')
    groups=[]
    for v in json.loads(metadata.read_bytes())['allocation']:
        name=v['label']
        if not name.startswith(tag+'_')or not name.replace('_','').isalnum():raise ValueError("attempt")
        review=args.root/'work'/(tag+'-receipts')/(name+'.verified.json')
        r=json.loads(review.read_bytes())
        assert r['accepted']and not any(r['controls']['errors'].values())
        out=sample(args.root/'实验'/name/'slot01')
        assert out['total']==r['actual'] and all(r['measurement'][k]==h for k,h in out['source'].items()if k in r['measurement'])
        print(name,r['terminal'],out['reads'],out['positive'],out['unpaired_positive'],out['prior_dash'],out['positive_after'])
        groups.append(dict(**out,terminal=r['terminal'],case=v['case'],id=name,review=digest(review)))
    with args.output.open('x',encoding='utf8')as g:json.dump(dict(segments=groups,source=digest(metadata),
          method=digest(Path(__file__)),scope='Descriptive contact windows. Conditions on exposure, not on all dashes. No efficacy or timing causation inferred.'),g,allow_nan=False,indent=1)
if __name__=="__main__":main()
