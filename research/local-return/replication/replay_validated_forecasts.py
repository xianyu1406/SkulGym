"""Verify every validation forecast from the exported features and three parameter sets."""
from pathlib import Path
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
import gzip,hashlib,json
import numpy as np
def check(test,text):
    if not test:raise ValueError(text)
def load(f):return json.loads(f.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(folder):
    d=folder/'held01';plan=load(d/'fit_protocol.json');chosen=load(d/'selection.json')
    fit=load(folder/'fit01/trained.json');p=folder/'验证输入.f32.gz'
    facts=load(folder/'联合证据.json')
    check(digest(p)==facts['features']and digest(d/'validation.f32.gz')==chosen['raw']and
          digest(d/'individual.json')==chosen['inputs']and digest(folder/'fit01/trained.json')==chosen['fit'],'wrong source')
    check(digest(d/'fit_protocol.json')==fit['precommit'] and fit['original']==digest(d/'original.json')==plan['source'],'fit')
    samples=np.frombuffer(gzip.decompress(p.read_bytes()),dtype='<f4').reshape(-1,67)
    readings=np.frombuffer(gzip.decompress((d/'validation.f32.gz').read_bytes()),dtype='<f4').reshape(-1,26)
    check(len(samples)==len(readings)==114135 and np.isfinite(samples).all(),'row count')
    check(np.array_equal(samples[:,:3],readings[:,[0,1,3]]),'episode, frame or outcome')
    sources={r['name']:r['sha256']for r in fit['results']};sources['original']=fit['original']
    for i,name in enumerate(('original','uniform','opportunity')):
        file=d/(name+'.json');obj=load(file);error=0
        check(digest(file)==sources[name],'wrong parameters')
        for j in range(1,25):
            idx=samples[:,0]==j
            x=np.ascontiguousarray(samples[idx,3:])
            for layer,width in enumerate((48,24,4)):
                w=np.asarray(obj['w%d'%layer],dtype='f4').reshape(width,-1)
                b=np.asarray(obj['b%d'%layer],dtype='f4')
                x=x@w.T+b
                if layer<2:x=np.maximum(0,x)
            pred=1/(1+np.exp(-np.clip(x,-27,27)))
            y=readings[idx,14+4*i:18+4*i]
            error=max(error,float(np.max(np.abs(pred-y))))
        check(error<.000002,'inference '+name);print('PASS',name,len(samples),'windows x 4 outputs, maximum absolute difference',error)
if __name__=='__main__':run(Path(__file__).resolve().parent)
