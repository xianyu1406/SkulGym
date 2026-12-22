"""Preserve a zero *measured engine-clock change* on leaving capture mode.

The original secondary diagnostic calls predict() with this series; it refuses
a nonpositive input. Its failure should not change the registered eligibility,
the recorded tape, or the primary predictor. All raw intervals are retained.
"""
from phase_holdout import *
def enroll(key,panel,build,until):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json')
    q=read(p)
    for k,f in [('protocol','phase_holdout.py'),('forecaster','clock_phase.py'),('window','phase_gate.py'),('method','timing_pairs.py')]:
        must(q[k]==sha(here/f),'frozen study '+k)
    docs=[];keep=[]
    for job in q['jobs']:
        name=job[0];probe=Trace(e/'实验'/name/'slot01')
        v=q['conditions'][name];f=e/'实验'/v['source']/'slot01/actions.bin'
        controls=tapetest(probe,f)
        must(v['tape']==sha(f)and proof(probe.slot)['complete']and not any(controls[k]for k in ('held_errors','unread','bind_errors','gaps','sensor_errors')),'original callbacks')
        must(probe.num==1680 and np.all(probe('speed')==1)and np.ptp(probe('fixedDt'))==0 and len(set(probe('room')))==1,'eligibility')
        encoded=encode_intervals(probe)
        h=float(probe('fixedDt')[0]);r=float(probe('engineSeconds')[0]-probe('physicalSeconds')[0])
        measured=(probe('fixedNext')-probe('fixed'))[:-1]
        primary=predict(r%h,h,probe('delta')[1:])
        changes=np.diff(probe('engineSeconds'))
        zeros=np.flatnonzero(changes==0)
        must((changes>=0).all(),'clock moved back')
        true_elapsed=probe('engineSeconds')-probe('engineSeconds')[0]
        diagnostic=np.diff(np.floor(((r%h)+true_elapsed)/h).astype('i8'))
        docs.append(dict(label=name,case=probe.end['case'],frames=probe.num,closed=probe.end['terminal'],eligible=True,outside=[],
            actual_fixed=controls['fixed_steps'],raw_source_intervals=len(measured),reported_step_errors=int(np.sum(primary!=measured)),
            time_counter_errors=None,secondary_unsupported_zero_ticks=zeros.tolist(),inferred_from_observed_elapsed_errors=int((diagnostic!=measured).sum()),
            first_errors=np.flatnonzero(primary!=measured)[:20].tolist(),time_bytes=hashlib.sha256(encoded).hexdigest()))
        print(name,'observed clock stall',zeros.tolist(),'reported interval mismatches',docs[-1]['reported_step_errors'])
        keep.append(name)
    must(len(keep)==4,'no source silently excluded')
    save(e/'核验'/(slug(panel)+'-eligibility.json'),dict(original=sha(p),records=docs,annotation='Initial secondary routine refused a zero clock step at handoff. Preserved missing secondary estimate, separate observed-time accounting only. Primary predictor and tape unmodified.',method=sha(Path(__file__))))
    prepare(panel,build,keep,until)
if __name__=='__main__':enroll(*sys.argv[1:4],float(sys.argv[4]))
