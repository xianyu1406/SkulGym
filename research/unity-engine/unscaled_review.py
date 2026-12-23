"""Validate the observed native double-press flag on both sides of a reset.
Distinguish bitwise first presses, interval joins and evidence of a downstream action.
"""
from engine_run import *
from epoch_review import entry_log
from time_review import Trace
from contact_review import proof
from collections import defaultdict,Counter
import numpy as np

def clocks(start,n):
    return np.float32(start)+np.arange(n,dtype='<f4')/np.float32(60.)

def check_key(times,actual,last):
    dt=np.diff(times)
    mismatch=(dt<np.float32(.5))!=actual[1:]
    elapsed=float(np.float32(times[0]-last))if last is not None else None
    return dict(within=len(dt),within_flag=int(actual[1:].sum()),within_errors=int(mismatch.sum()),
        near_cutoff=int((np.abs(dt-.5)<.001).sum()),negative_within=int((dt<0.).sum()),
        cross=elapsed,first_flag=bool(actual[0]),cross_error=None if last is None else bool(actual[0])!=(elapsed<.5))

def run(name):
    d=envroot('SKUL_EVIDENCE')/'实验'/slug(name);s=read(d/'safety.json');options=read(d/'manifest.json')['options'];cfg=options['extra']
    must(s['no_clients']and s['original_binaries_unchanged']and not s['faults']and s['save_unchanged'],'closure')
    must(options['slots']==1 and cfg['LAB_CLOCK']=='simulation' and cfg['LAB_WARM']=='1','profile')
    home=d/'slot01';carry=cfg.get('LAB_UNSCALED_CARRY')=='1'
    last={};prev=None;remarks=[];c=Counter()
    for j in range(options['repeats']):
        t=Trace(home,j)
        must(proof(home,j)['complete'],'marker')
        curr=entry_log(home/('epoch-%03d.tsv'%j),cfg['LAB_CONTINUITY'],t.num,prev)
        expected=prev['unscaledEnd']-prev['baseUnscaledEnd']if prev and carry else 0.
        must(abs(curr['unscaledOffset']-expected)<.0001,'applied carry')
        times=clocks(curr['unscaledStart'],t.num)
        bits=t('pressed').astype('i4');doubles=t('inputDouble').astype('i4')
        c['double_without_new_press']+=int(np.count_nonzero(doubles&~bits))
        c['inputs']+=t.num
        rows=[]
        for k in range(18):
            positions=np.flatnonzero(bits&(1<<k))
            if not len(positions):continue
            used=times[positions];seen=(doubles[positions]&(1<<k))!=0
            v=check_key(used,seen,last.get(k))
            v.update(bit=k,tick=int(positions[0]))
            for key in ['within','within_flag','within_errors','negative_within','near_cutoff']:c[key]+=v[key]
            if v['cross']is not None:
                c['across']+=1
                c['across_flags']+=int(v['first_flag'])
                c['across_prediction_errors']+=int(v['cross_error'])
                if v['cross']<0:
                    c['across_negative']+=1
                    c['double_after_rollback']+=int(v['first_flag'])
                if v['cross']>=.5 and v['first_flag']:c['late_flag']+=1
            else:c['no_predecessor']+=1
            rows.append(v)
            last[k]=used[-1]
        remarks.append(dict(seq=j,difference=curr['unscaledGap']if j else None,keys=rows,clock=sha(home/('epoch-%03d.tsv'%j)),trace=sha(home/('meter-%03d.f64'%j))))
        prev=curr
    return dict(carry=carry,case=options['case'],rows=remarks,counts=c)

def audit(protocol,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(protocol)+'.json');plan=read(p)
    results={};totals=defaultdict(Counter)
    for job in plan['jobs']:
        r=run(job[0]);results[job[0]]=r
        totals['continuous'if r['carry']else'rebase'].update(r['counts'])
    save(e/'核验'/(slug(out)+'.json'),dict(study=sha(p),code=sha(Path(__file__)),results=results,by_mode=totals,
         limits='Key events in the same process are not independent. No direct inference of damage or strategy effects from a button flag. First observed press of an unseen key has no time predecessor.'))
    for k,v in totals.items():print(k,dict(v))
    print('PASS observed double press accounting',len(results))
if __name__=='__main__':audit(*sys.argv[1:3])
