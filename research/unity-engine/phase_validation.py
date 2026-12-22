"""Offline holdout applications of the initial-phase veto."""
from phase_gate import feasible,status
from clock_phase import *
from itertools import combinations

def validate(protocol,out):
    e=envroot('SKUL_EVIDENCE');q=read(e/'work'/(slug(protocol)+'.json'));groups={};checks=[];counts=Counter();total=0;errors=0
    for job in q['jobs']:
        p=e/'实验'/job[0]
        file=Path(job[job.index('--tape')+1]).with_suffix('.times')
        ref=file.parent.name
        raw=file.read_bytes();ticks=np.frombuffer(raw,offset=12,dtype='<f4').reshape(-1,3)[:,0].astype('<f8')
        external=np.r_[ticks[1:],ticks[-1]].tolist()
        record,actual,expect=sample(file,p);phase=record['phase_s'];period=record['fixed_s']
        bounds=feasible(phase,period,external)
        groups.setdefault(ref,[]).append((job[0],period,bounds,actual,phase))
        counts[ref]+=record['wrong'];total+=record['inputs'];errors+=record['wrong']
    for ref,group in groups.items():
        for (a,h,window,x,_),(b,h2,_,y,d)in combinations(group,2):
            must(h==h2,'changed step')
            estimated=status(d,h,window)
            observed=int((x!=y).sum())
            checks.append(dict(tape=ref,a=a,b=b,window_fraction=[r/h for r in window],residual_fraction=d%h/h,
                gate=estimated,changes=observed,false_match=estimated=='compatible'and observed!=0,
                false_veto=estimated=='different'and observed==0))
    summary=dict(inputs=total,forecast_errors=errors,pairs=len(checks),false_matches=sum(r['false_match']for r in checks),
             false_rejections=sum(r['false_veto']for r in checks),outputs=Counter(r['gate']for r in checks),
             observed_different=sum(r['changes']>0 for r in checks))
    save(e/'核验'/(slug(out)+'.json'),dict(counts=summary,checks=checks,algorithm=sha(here/'phase_gate.py'),
           observer=sha(Path(__file__)),protocol=sha(e/'work'/(protocol+'.json'))))
    print('PASS calculated windows',summary)
if __name__=='__main__':validate(*sys.argv[1:3])
