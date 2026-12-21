"""Separate sparse entity observations from a dense player-state projection.
State features and object compatibility live in this adapter, not in the inference.
"""
import json,hashlib,gzip,math
from zipfile import ZipFile
from collections import defaultdict
def key(seq):
    return hashlib.sha256(json.dumps(seq,separators=(',',':'),ensure_ascii=False).encode('utf8')).hexdigest()[:24]
def snapshot(row):
    if any(k not in row for k in ('objectNames','objects','stock')):return None
    names=row['objectNames'];geo=row['objects'];stock=row['stock']
    if names is None or geo is None or stock is None:return None
    if not(len(names)==len(stock)and len(geo)==len(names)*6):raise ValueError('entity shape')
    units=defaultdict(list)
    for i,name in enumerate(names):
        entity=key((name,stock[i]))
        state=geo[i*6:i*6+5]
        if not all(isinstance(v,(float,int))and math.isfinite(v)for v in state):raise ValueError('entity coordinate')
        units[entity].append(state)
    return [key((row['chapter'],row['room'],row['map'])),dict(units)]
def collect(path,limit):
    items=[];prev=-1
    with ZipFile(path)as z:
        with gzip.GzipFile(fileobj=z.open('states.jsonl.gz'))as f:
            for s in f:
                a=json.loads(s);k=int(a['frame'])
                if k>=limit:break
                if not k>prev:raise ValueError('nonunique or reversed sample index')
                prev=k
                items.append([k,snapshot(a)])
    return items
def compare(left,right,stop,eps=.001):
    a={k:x for k,x in left if k<stop};b={k:x for k,x in right if k<stop}
    shared=sorted(a.keys()&b.keys())
    valid=0;unique=0;missing=0;rooms=0;dup=0;mismatch=0;comparable=0
    first=None;last=None;unit_diff=None
    for tick in shared:
        if a[tick]is None or b[tick]is None:
            missing+=1;continue
        zone,p=a[tick];other,q=b[tick]
        if other!=zone:
            rooms+=1;continue
        valid+=1
        if {k:len(v)for k,v in p.items()}!={k:len(v)for k,v in q.items()}:
            mismatch+=1
            if unit_diff is None:unit_diff=tick
            continue
        keys=sorted(p)
        comparable+=1
        for k in keys:
            if len(p[k])!=1:
                dup+=1;continue
            unique+=1;last=tick
            x=p[k][0];y=q[k][0]
            if first is not None:continue
            fx,fy=abs(x[0]-y[0]),abs(x[1]-y[1])
            flags=x[2:5]!=y[2:5]
            if fx>eps or fy>eps or flags:
                first=dict(tick=tick,unit=k,offset_x=fx,offset_y=fy,changed_usability=flags,left=x,right=y)
    return dict(left=len(a),right=len(b),common=len(shared),valid=valid,missing=missing,room_gaps=rooms,comparable=comparable,
        different_sets=mismatch,first_set=unit_diff,duplicated=dup,unique=unique,last_unique=last,first=first,
        equal_when_observed=(unique>0 and first is None and mismatch==0 and rooms==0 and missing==0 and not dup))
def tests():
    obj=dict(room=0,map='hall',chapter='castle',objectNames=['unit'],objects=[0,1,1,1,1,0],stock=['id'])
    a=snapshot(obj);b=snapshot(dict(obj,objects=[0,1.5,1,1,1,0]));c=snapshot(dict(obj,stock=['unknown']))
    assert compare([[1,a]],[[1,a]],5)['equal_when_observed']
    assert compare([[1,a]],[[1,b]],5)['first']['offset_y']==.5
    assert compare([[1,a]],[[1,c]],5)['different_sets']==1
    assert compare([[1,a]],[[2,b]],5)['first']is None
    assert compare([[1,a]],[[1,b]],1)['unique']==0
    assert not compare([[1,a]],[[1,None]],5)['equal_when_observed']
    d=snapshot(dict(obj,objectNames=['u','u'],objects=obj['objects']*2,stock=['s','s']))
    assert compare([[1,d]],[[1,d]],5)['duplicated']==1
    print('PASS entity correspondence, common ticks, strict prefix, changed stock, missing and duplicate data')
if __name__=='__main__':tests()
