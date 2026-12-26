"""Measure exactly which presentation submissions were reached or omitted."""
from engine_sets import *
from loop_budget import phases
import numpy as np
import csv

def counts(m,policy):
    must(m.ndim==2 and m.shape[1]==7 and len(m)>0 and np.all(m>=0)and
         np.array_equal(m[:,0],np.arange(len(m))),'event clock')
    tick,images,candidate,off,with_fx,masked,other=m.T
    must(np.array_equal(images,candidate+with_fx+masked),'unassigned category')
    must(policy in ('original','measure','geometry'),'profile')
    if policy=='original':
        must(not np.any(m[:,1:]),'original path received patch')
    else:
        must(np.any(candidate>0),'no opportunity')
        if policy=='geometry':must(np.array_equal(off,candidate),'improper draw filter')
        else:must(not np.any(off),'negative control changed work')
    return dict(plain=int(images.sum()),allowed=int(candidate.sum()),skipped=int(off.sum()),modified=int(with_fx.sum()),masks=int(masked.sum()),other=int(other.sum()),eligible_ticks=int((candidate>0).sum()))
def inspect(slot,policy):
    t=Trace(slot);file=slot/'geometry-counts.bin';check=slot/'geometry-check.tsv'
    m=np.fromfile(file,'<i4').reshape(-1,7)
    with check.open(encoding='utf-8-sig')as f:q=list(csv.DictReader(f,delimiter='\t'))
    must(len(q)==1 and q[0]==dict(mode=policy,steps=str(t.num),issues='0',complete='True',device='Null')and
         t.num==len(m),'all control windows')
    z=phases(slot/'loop-000.tsv',t.num,t.frequency)
    stage=z['readings']['PostLateUpdate/PlayerUpdateCanvases']
    c=counts(m,policy)
    return dict(**c,inputs=t.num,file=sha(file),receipt=sha(check),loop=z['source'],calls=stage['calls'],
          canvas_us=stage['per_control_us'],active=t.end['wall'],show_key=hashlib.sha256(m[:,[1,2,4,5,6]].copy().tobytes()).hexdigest())
def report(key):
    e=envroot('SKUL_EVIDENCE');file=e/'核验'/(slug(key)+'_report.json')
    x=read(file);runs=[];bycase=defaultdict(lambda:defaultdict(list))
    for row in x['runs']:
        name=row['label'];slot=e/'实验'/name/'slot01'
        g=row['signature']['flags']['LAB_PRESENT_PATH'];c=row['profile'];v=inspect(slot,g)
        must(row['width']==1 and v['inputs']==row['measurements']['inputs'],'single')
        runs.append(dict(label=name,case=c,kind=g,**v))
        bycase[c][g].append(v)
    clean=x['approved_for_comparison']
    for name,cells in bycase.items():
        for k,items in cells.items():
            print(name,k,len(items),*[round(statistics.fmean(t[var]for t in items),3) for var in ('plain','allowed','skipped','canvas_us','active')])
    save(e/'核验'/(key+'_support.json'),dict(code=sha(Path(__file__)),source=sha(file),clean=clean,details=runs,
         scope='Each original game update produced a geometry submission count. The observed projection does not exhaust UI state or prove fidelity beyond the measured encounters.'))
if __name__=='__main__':report(sys.argv[1])
