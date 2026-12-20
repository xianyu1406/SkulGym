"""Emit a small, deterministic parity suite from completed real runs (local only)."""
import sys,json,math,gzip
from pathlib import Path
import numpy as np
from extract import features
root=Path(__file__).resolve().parents[1]
m=json.loads((root/'models/risk.json').read_text(encoding='utf8'))
def forward(v):
    h=np.array(v,dtype=np.float32)
    for i in range(3):
        w,b=(np.array(m[k+str(i)],dtype=np.float32) for k in 'wb')
        h=w.reshape(len(b),-1)@h+b
        if i<2:h=np.maximum(h,0)
    return float(1/(1+np.exp(-h[0])))
def main():
    errors=[];count=0
    with Path(sys.argv[1]).open('w',encoding='utf8') as f:
        for run in map(Path,sys.argv[2:]):
            with gzip.open(run/'states.jsonl.gz',mode='rt',encoding='utf8') as src:
                for j,line in enumerate(src):
                    if j%13:continue
                    s=json.loads(line)
                    if not s['enemies'] or s['blocked'] or s['dialogue']:continue
                    keys='x y footX footY bodyHeight halfWidth vx vy enemies enemyBoxes projectiles grounded wallLeft wallRight actionType airJumpCount enemyMotionClips'.split()
                    fields={k:s[k] for k in keys}
                    vec=features(fields);p=forward(vec)
                    f.write(json.dumps(dict(s=fields,features=vec,probability=p),allow_nan=False,ensure_ascii=False)+'\n')
                    if s.get('risk',0)>0:errors.append(abs(p-s['risk']))
                    count+=1
    print(count,'checks',len(errors),'live',max(errors,default=None))
if __name__=='__main__':main()
