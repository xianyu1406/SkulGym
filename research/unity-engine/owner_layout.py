"""Decompose ordinal differences into call order, actor type and spatial support.

All summaries are secondary, never substitute for an initial coverage test.
No identifiers from independent processes are joined by their actual value.
"""
import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path
from engine_run import envroot, must, read, sha, save, slug

def frame_set(source):
    # pre-call, one observation per distinct owner, ordered by first callback
    result=defaultdict(dict)
    for row in struct.iter_unpack('<10i4f',source):
        t,_,_,_,after,local,category,_,_,_,x,y,_,_=row
        if not after and local:
            result[t].setdefault(local,(category,x,y))
    return {t:list(values.values()) for t,values in result.items()}

def decompose(a,b,end):
    fields=['ordered','category','typed_position','position']
    first=dict.fromkeys(fields)
    witness={}
    for t in sorted(set(a)|set(b)):
        if t>=end:break
        x,y=a.get(t,[]),b.get(t,[])
        if x==y:continue
        delta=[True,Counter(u[0] for u in x)!=Counter(u[0] for u in y),
               Counter(x)!=Counter(y),Counter(u[1:] for u in x)!=Counter(u[1:] for u in y)]
        if first['ordered'] is None:
            witness=dict(left=x,right=y,typed_same=not delta[2],spatial_same=not delta[3])
        for name,changed in zip(fields,delta):
            if changed and first[name] is None:first[name]=t
    return dict(first=first,witness=witness,exclusive_limit=end)

def report(tag):
    e=envroot('SKUL_EVIDENCE');output=e/'核验';src=output/(slug(tag)+'_owner.json')
    name=output/(tag+'_layout.json');data=read(src)
    fix=output/(tag+'_correction.json')
    must(read(fix)['observation']==sha(src),'reader')
    observations={};summaries=[]
    for row in data['runs']:
        label=slug(row['label']);path=e/'实验'/label/'slot01/owner.bin'
        must(sha(path)==row['owner']['payload']['owner.bin'] and not row['owner'].get('missing',0),'local data')
        observations[label]=frame_set(path.read_bytes())
    for p in data['pairs']:
        i,j=p['left'],p['right'];edge=p['edge']['first_recorded_change']
        end=edge if edge is not None else p['edge']['common']
        result=decompose(observations[i],observations[j],end)
        summaries.append(dict(case=p['case'],left=i,right=j,edge=edge,**result))
        print(i,j,edge,result['first'])
    obj=json.loads(json.dumps(dict(original=sha(src),check=data['checked'],review=sha(fix),program=sha(Path(__file__)),
         pairs=summaries,scope='Pre-call first observation per actor per tick up to, excluding, the earliest recorded random change. No proof of object identity, all live units or causality.')))
    if name.exists():must(obj==read(name),'repetition')
    else:save(name,obj)
if __name__=='__main__':report(sys.argv[1])
