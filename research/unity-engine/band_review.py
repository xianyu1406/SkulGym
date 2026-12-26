"""Within-trajectory complementary timing. The treatment affects only plain image draws.
No simulation clock, player action, question deadline, entity or interaction is changed.
"""
from engine_sets import *
from null_draw_review import counts
import numpy as np
import csv

def assignments(n,flag,size=120):
    if type(flag)is not int or flag not in (0,1)or type(size)is not int or size<1 or type(n)is not int or n<=0 or n%(2*size):
        raise ValueError('balanced blocks required')
    k=np.arange(n)//size
    on=((k^(k//2))&1)==flag
    must(int(on.sum())==n//2,'balance')
    return on
def collapse(a,b,flag):
    a=np.asarray(a);b=np.asarray(b)
    must(a.ndim==b.ndim==1 and len(a)==len(b)and np.isfinite(a).all()and np.isfinite(b).all()and min(a.min(),b.min())>0,'timing')
    mask=assignments(len(a),flag);x=np.where(mask,a,b);y=np.where(mask,b,a)
    def rate(raw):return float(1e6/np.mean(raw))
    block=(y-x).reshape(-1,120).mean(axis=1)
    return dict(exposures=len(a),control_us=float(y.mean()),on_us=float(x.mean()),gain=float(y.sum()/x.sum()-1),
        saved_us=float(y.mean()-x.mean()),comparison_hz=[rate(y),rate(x)],net_faster=int(np.count_nonzero(block>0)),
        periods=len(block),period_median_saving=float(np.median(block)),periods_us=block.tolist())
def observe(h,policy):
    t=Trace(h);m=np.fromfile(h/'geometry-counts.bin',dtype='<i4').reshape(-1,7)
    with (h/'geometry-check.tsv').open(encoding='utf-8-sig')as f:rows=list(csv.DictReader(f,delimiter='\t'))
    must(len(m)==t.num and rows==[dict(mode=policy,steps=str(t.num),issues='0',complete='True',device='Null')],'measured scope')
    on=assignments(t.num,int(policy[-1]))
    must(np.array_equal(m[:,3],np.where(on,m[:,2],0)),'band assignment')
    full=m.copy();full[:,3]=0
    coverage=counts(full,'measure')
    eligible=hashlib.sha256(m[:,[1,2,4,5,6]].copy().tobytes()).hexdigest()
    return dict(eligibility=eligible,skipped=int(m[:,3].sum()),event=sha(h/'geometry-counts.bin'),measured=sha(t.slot/'meter-000.f64'),coverage=coverage),t
def review_bands(tag):
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(tag)+'_report.json');v=read(f)
    prior=e/'核验/draw_audit26_support.json';q=read(prior)
    ref={u['case']:u['show_key']for u in q['details']}
    results=[];runs=v['runs'];must(len(runs)%2==0,'unpaired process')
    for i in range(0,len(runs),2):
        a,b=runs[i:i+2];case=a['profile']
        flags=[r['signature']['flags']['LAB_PRESENT_PATH']for r in (a,b)]
        must(b['profile']==case and set(flags)=={'bands0','bands1'},'complements')
        measured=[observe(e/'实验'/r['label']/'slot01',flag)for r,flag in zip((a,b),flags)]
        (x,tx),(y,ty)=measured;ind=int(flags[0][-1])
        ok=v['cases'][case]['all_matched']and v['cases'][case]['complete']and x['eligibility']==y['eligibility']==ref[case]
        d=dict(case=case,samples=[x,y],coverage_equal=x['eligibility']==y['eligibility']==ref[case],qualified=ok)
        if ok:
            # Both sides cover all indices once. Use the time from input to
            # the next fully observed update. Batch-boundary idle time is a separate figure.
            d['timing']=collapse(tx('total'),ty('total'),ind)
            d['engine_outside_observer']=collapse(tx('total')-tx('agentTotal'),ty('total')-ty('agentTotal'),ind)
            d['nominal_interval']=collapse(np.r_[np.diff(tx('stamp'))/tx.frequency*1e6,tx('total')[-1]],
                np.r_[np.diff(ty('stamp'))/ty.frequency*1e6,ty('total')[-1]],ind)
        results.append(d)
        print('paired',case,ok,x['coverage']['allowed'],x['skipped']+y['skipped'],
              [round(d[k]['gain']*100,3)for k in ('timing','engine_outside_observer','nominal_interval')]if ok else'withheld')
    save(e/'核验'/(tag+'_bands.json'),dict(review=sha(Path(__file__)),study=sha(f),audit=sha(prior),pairs=results,
         scope='Same frame positions are measured under both assignments. Adjacent frames and blocks are dependent. A crossover estimates marginal cost with the instrument running; compare separately to cold unmodified starts.'))
def plan(key,until):
    e=envroot('SKUL_EVIDENCE');p=e/'核验/draw_pair26_support.json';q=read(p)
    must(q['clean']and all(v['skipped']==v['allowed']for v in q['details']if v['kind']=='geometry'),'initial comparison')
    rows=[]
    for c,n in [('hero',0),('tree',1),('tree',0),('hero',1)]:
        for v in [n,1-n]:
            rows.append(condition(c,build='bands26',extra=dict(LAB_PRESENT_PATH='bands'+str(v))))
    register(key,rows,until,'Counterbalanced 120-tick dose between constant inputs and complementary independent starts. No interval is an independent game. Only exact core and per-tick eligibility matches count.',previous=['draw_audit26_support','draw_pair26_support'])
if __name__=='__main__':review_bands(sys.argv[1])
