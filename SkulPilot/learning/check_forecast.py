"""Check exported weights against sparse game snapshots paired with dense observations."""
import argparse,sys,json,gzip,zlib
from pathlib import Path
import numpy as np
try:from orjson import loads
except ImportError:from json import loads
def infer(net,x):
    a=x
    for j in range(3):
        w=np.asarray(net['w'+str(j)],np.float32).reshape(net['dimensions'][j+1],-1)
        b=np.asarray(net['b'+str(j)],np.float32)
        y=a@w.T+b
        a=np.maximum(y,0) if j<2 else 1/(1+np.exp(-y))
    return a
def match(folder,model):
    net=loads(model.read_bytes())
    path=folder/'experience.f32'
    snapshot=folder/'states.jsonl.gz'
    if path.exists():
        blob=path.read_bytes();z=zlib.decompressobj(31);lines=z.decompress(snapshot.read_bytes()).splitlines()[:-1]
    else:
        with gzip.open(path.with_suffix('.f32.gz'),'rb') as f:blob=f.read()
        with gzip.open(snapshot,'rb') as f:lines=f.readlines()
    a=np.frombuffer(blob,dtype='<f4',count=len(blob)//224*56).reshape(-1,56)
    r={int(v):i for i,v in enumerate(a[:,47])}
    keys=[6,7,8,11,14,15,16,27,32,34]
    pairs=[]
    for row in lines:
        q=loads(row);t=q['frame']
        if t not in r or not q.get('harm9') or q['blocked'] or q['dialogue']:continue
        i=r[t];state=a[i]
        if state[48]!=q['room']:continue
        x=np.zeros(64,np.float32);x[:40]=state[:40]
        x[40:44]=state[54],state[53],min(1,state[44]/20),max(0,state[52])/10
        for offset,first in [(3,44),(9,54)]:
            if t-offset in r and a[r[t-offset],48]==state[48]:x[first:first+10]=state[keys]-a[r[t-offset],keys]
        target=[q[k] for k in ('harm3','harm9','harm21','exposed9')]
        pairs.append((x,target,t))
    if not pairs:raise ValueError('No dense, overlapping samples')
    x,y,frames=map(np.asarray,zip(*pairs))
    prob=infer(net,x)
    error=np.abs(y-prob)
    return dict(run=folder.name,n=len(pairs),outputs=int(error.size),mean=float(error.mean()),max_error=float(error.max()),
            outside_tolerance=int(np.sum((error>2e-5).any(axis=1))),worst=int(frames[np.argmax(error.max(axis=1))]))
if __name__=='__main__':
    pa=argparse.ArgumentParser();pa.add_argument('run',type=Path);pa.add_argument('model',type=Path)
    a=pa.parse_args();res=match(a.run,a.model);print(json.dumps(res))
    if res['outside_tolerance']:raise SystemExit(1)

