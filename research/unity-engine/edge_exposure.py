"""Account for every *allocated* clock variant including out-of-scope play.
No replacement runs after a controlled input. Retain raw records for diagnosis.
"""
from clock_edges import *
from delivery_audit import account
from collections import Counter
import struct
def stopped(d,origin):
    session=d/'slot01';m=read(d/'manifest.json')
    abnormal=read(session/'failure.json')
    guard=read(d/'safety.json');status=read(session/'exit.json')
    must(guard['save_unchanged']and guard['original_binaries_unchanged']and guard['no_clients']and status['code']==0 and
       status['exited']and not status['forced']and status['removed'],'unclean exit')
    measure=session/'meter-000.f64';result=account(measure)
    must(not result['errors']and not result['complete'],'pending trajectory audit')
    state=table(session/'replay-clock.tsv')
    callbacks=table(session/'callbacks-000.tsv')
    cols=measure.with_suffix('.layout').read_text(encoding='utf-8-sig').splitlines()[0].split()
    raw=np.fromfile(measure,dtype='<f8').reshape(-1,len(cols));n=len(raw)
    must(n==state['applied']==result['n']and state['restoredHz']==60 and n<origin.num,'boundary')
    must(np.array_equal(raw[:,cols.index('mask')],origin('mask')[:n]),'partial control')
    times=raw[:,cols.index('fixedNext')]-raw[:,cols.index('fixed')]
    ref=origin('fixedNext')[:n]-origin('fixed')[:n]
    return dict(inputs=n,requested=origin.num,first_unreported=n,worker_error=abnormal['message'],last_two={k:raw[-2:,cols.index(k)].tolist()for k in
        ('tick','unity','unityNext','speed','hp','taken','damage','roomNext','fixed','fixedNext','delta')},
        earlier_step_differences=int(np.sum(times!=ref)),triggered=guard['faults'],evidence=result,callbacks=callbacks,clock=state)

def report(key,out):
    root=envroot('SKUL_EVIDENCE');d=root/'work'/(slug(key)+'.json');s=read(d)
    full=[];incomplete=[]
    for job in s['jobs']:
        p=root/'实验'/slug(job[0]);defn=s['labels'][p.name];origin=defn['source']
        q=s['inputs'][origin];tape=Path(job[job.index('--tape')+1]);must(sha(tape)==q['tape'] and sha(tape.with_suffix('.times'))==q['clock']and sha(tape.with_suffix('.phase'))==q['initial'],'stimulus')
        must(read(p/'manifest.json')['options']['extra']==json.loads(job[job.index('--extra')+1]),'allocated intervention')
        if (p/'timing.json').is_file()and read(p/'timing.json')['frames']==q['n']:
            full.append(evaluate(root,p,defn,q))
        else:
            ref=Trace(root/'实验'/origin/'slot01')
            if not (p/'timing.json').exists():
                failures=stopped(p,ref)
            else:
                t=Trace(p/'slot01');tapetest(t,tape)
                must(t.end['terminal']!='budget'and t.num<q['n'],'shorter record')
                failures=dict(inputs=t.num,requested=q['n'],early=t.end['terminal'])
            incomplete.append(dict(name=p.name,source=origin,mode=defn['mode'],detail=failures))
    arms={}
    for mode in VARIANTS:
        v=[r for r in full if r['condition']==mode]
        other=[r for r in incomplete if r['mode']==mode]
        total=len(v)+len(other)
        arms[mode]=dict(assigned=total,completed=len(v),unusable=len(other),unknown_tail=sum(r['detail']['requested']-r['detail']['inputs']for r in other),
              inputs=sum(r['inputs']for r in v),different=sum(r['changed_steps']for r in v),last_errors=sum(r['last_mismatch']for r in v),
              exact_complete_steps=sum(r['all_steps']==0 for r in v),exact_complete_core=sum(r['first_core']is None for r in v),
              same_end=sum(not r['end_diff']for r in v),median_hz=statistics.median(r['rate']for r in v)if v else None)
        print(mode,arms[mode])
    z=root/'核验'/(slug(out)+'.json')
    save(z,dict(arms=arms,complete=full,not_complete=incomplete,source=sha(d),version=sha(Path(__file__))))
    print('PASS preserved assignments',len(full),len(incomplete))
if __name__=='__main__':report(*sys.argv[1:3])
