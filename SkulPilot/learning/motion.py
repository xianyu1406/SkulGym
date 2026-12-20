"""Decode per-actor motion features from an opt-in local training run."""
from pathlib import Path
import numpy as np
import zlib, sys
fields = 'frame room dm kind eid unit pose action x y vx vy life cap face norm frozen invuln width height time duration rate barrier px py dx dy half tall facing ground hp shield loss dealt head doing animation clock dash rem swap immune key choice risk forecast left bottom right top l b r t eta telegraph harm source resist evade maximum shots'.split()
assert len(fields)==64
def read(folder):
    d=Path(folder)
    data=zlib.decompressobj(wbits=-15)
    a=data.decompress((d/'motion.raw.deflate').read_bytes())
    a=np.frombuffer(a,dtype='<f4',count=len(a)//256*64).reshape(-1,64)
    names=['']+(d/'motion.names').read_text(encoding='utf8').splitlines()
    return a, names
def groups(folder,kinds=(2,3)):
    a,names=read(folder)
    idx=np.isin(a[:,3],kinds)
    for eid in np.unique(a[idx,4]):
        actor=a[(a[:,4]==eid)&idx]
        if int(actor[:,5].max())>=len(names):continue
        out=actor.view([(key,'<f4') for key in fields]).reshape(-1).view(np.recarray)
        yield names,int(eid),out
def describe(path):
    for n,e,a in groups(path,(1,2,3)):
        hits=(a.harm>0)
        if a.kind[0]<2 and not hits.any():continue
        print(f'{int(a.room[0]):3d} {int(a.frame[0]):7d} {n[int(a.unit[0])]:30s} {len(a):5d} steps {int(hits.sum()):3d} hits {a.harm.sum():7.1f} damage, telegraphs {int(np.sum(a.eta<30)):4d}, active {int(np.sum(a.right>a.left)):4d}')
if __name__=='__main__':
    for p in sys.argv[1:]:describe(p)
