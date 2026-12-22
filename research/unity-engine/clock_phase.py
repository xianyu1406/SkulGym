"""Diagnose fixed-step boundaries without altering the number or order of callbacks.

The phase model uses the time difference measured just once at the beginning of
the replay. Subsequent inputs are the external, measured time intervals. No
observed physics counts, poses, effects or random states enter the predictor.
"""
from __future__ import annotations
from time_tape import *
from itertools import combinations

def predict(phase,step,recorded):
    require=np.asarray(recorded,dtype='f8')
    must(math.isfinite(phase)and step>0 and require.ndim==1 and np.isfinite(require).all()and np.all(require>0),'clock inputs')
    # No optimization over fitted offsets, no clamping to a known count.
    cumulative=np.r_[phase,phase+np.cumsum(require)]
    return np.diff(np.floor(cumulative/step).astype('i8'))

def sample(tape,entry):
    t=Trace(entry/'slot01')
    must(np.all(t('speed')==1.)and np.ptp(t('fixedDt'))==0,'constant-speed trial')
    signals=tape.read_bytes()
    magic,n,head=struct.unpack_from('<iii',signals)
    must(magic==0x42545053 and n==t.num and len(signals)==12+n*12,'clock samples')
    src=np.frombuffer(signals,offset=12,dtype='<f4').reshape(n,3).astype('f8')
    dt=src[:,0]
    must(np.array_equal(t('delta'),dt),'scaled interval replay changed')
    tapetest(t,tape.with_suffix('.bin'));must(proof(t.slot)['complete'],'end-of-frame')
    phase=t('engineSeconds')-t('physicalSeconds')
    step=float(t('fixedDt')[0])
    interpreted=phase[0]%step
    measured=(t('fixedNext')-t('fixed')).astype('i8')
    q=np.r_[dt[1:],dt[-1]]
    predictions=predict(float(interpreted),step,q)
    expected_at_zero=predict(0.,step,q)
    wrong=np.flatnonzero(predictions!=measured)
    physics_error=np.diff(t('physicalSeconds'))-measured[:-1]*step
    elapsed_error=np.diff(t('engineSeconds'))-q[:-1]
    mismatch=np.flatnonzero(measured!=1)
    record=dict(tag=entry.name,inputs=n,phase_s=float(phase[0]),fixed_s=step,relative=float(interpreted/step),
          min_fraction=float(min(phase)/step),max_fraction=float(max(phase)/step),
          altered=int(len(mismatch)),fixed=int(measured.sum()),predicted=int(predictions.sum()),
          wrong=int(len(wrong)),first_wrong=wrong[:20].tolist(),wrong_zero=int(np.sum(expected_at_zero!=measured)),
          physics_change_error=float(np.max(np.abs(physics_error))),
          elapsed_change_error=float(np.max(np.abs(elapsed_error))),nonunit=mismatch[:24].tolist(),
          unmodified=sha(t.slot/'meter-000.f64'),external=sha(tape))
    return record,measured,predictions
def analyze(key,tag):
    e=envroot('SKUL_EVIDENCE');spec=read(e/'work'/(slug(key)+'.json'))
    rows=[];group=[];paired=[]
    for j,name in enumerate(spec['order']):
        items={}
        for r in ('a1','a2','b1','b2'):
            label='%s_%02d%s'%(key,j+1,r)
            t=e/'核验'/key/name/'input.times'
            must(sha(t)==spec['inputs'][name]['clock'],'external time changed')
            row,m,p=sample(t,e/'实验'/label)
            items[r]=(m,p);rows.append(row)
            print(label,'phase fraction',round(row['relative'],6),'errors',row['wrong'],'zero',row['wrong_zero'],'clock residual (us)',round(row['physics_change_error']*1e6,5),round(row['elapsed_change_error']*1e6,5))
        for a,b in combinations(items,2):
            x,y=items[a];u,v=items[b]
            true=x!=u;forecast=y!=v
            paired.append(dict(source=name,left=a,right=b,differ=int(np.sum(true)),predicted=int(np.sum(forecast)),
                  missed=int(np.sum(true&~forecast)),false_positive=int(np.sum(~true&forecast))))
    f=e/'核验'/(slug(tag)+'.json')
    save(f,dict(rows=rows,pairs=paired,source=sha(e/'work'/(key+'.json')),script=sha(Path(__file__))))
    print('PASS phase diagnostic',len(rows),sum(q['inputs']for q in rows),sum(q['wrong']for q in rows))
if __name__=='__main__':analyze(*sys.argv[1:3])
