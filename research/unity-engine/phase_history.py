"""Calibrate fixed, overlapping cold starts from independent, fully observed groups."""
from overlap_launch import connect,ROOT
from launch_impact import read,sha,must,audit
from phase_forecast import bound,check_actual
from collections import defaultdict
import sys

def records(m,key):
    from evidence import readrows
    e=m.envroot('SKUL_EVIDENCE');d=m.envroot('SKUL_LAB');z=e/'核验';stamp=m.slug(key)
    form=e/'work'/(stamp+'.json');study=read(form);path=z/(stamp+'_report.json');table=read(path)
    cert=z/(stamp+'_stage.json');proof=read(cert)
    must(table['protocol']==sha(form)and table['method']==sha(m.here/'engine_sets.py')and
        study['controller']==sha(e/'基准/controller.json')and study['topology']==m.layout()and
        study['methods']==m.methods()and study['engine']==sha(d/'content/UnityPlayer.dll')and
        study['binaries']['pureclock26']==sha(d/'builds/pureclock26/bin/SkulGym.dll')and
        proof['gate']==m.generator()and proof['source']==sha(path)and proof['extend']and
        read(z/(stamp+'_costs.json'))==audit(path,cert),'approved workload')
    for trial in table['runs']:
        label=trial['label'];w=trial['width'];case=trial['profile'];depth=trial['signature']['depth']
        h=e/'实验'/label;sig=m.signature(m.cell(case,w,depth))
        receipt=e/'work'/(key+'-receipts')/(label+'.verified.json');a=read(receipt);v=trial['measurements']
        launch=receipt.parent/(label+'.json');proof_run=read(launch)
        must(trial['signature']==sig and sha(receipt)==trial['sha']and a['results']==v and
            a['code']==sha(m.here/'engine_bench.py')and a['receipts']==sha(launch)and not proof_run['code']and
            proof_run['study']==sha(form)and v['finished']and v['callbacks']==v['steps']==v['inputs']==w*sig['frames'] and
            study['tapes'][case]==m.donor(case)and study['design']==sha(e/'基准/design02.json')and
            all(t['equivalent']for t in trial['against_reference']),'projection')
        f=h/'resources.jsonl';safe=read(h/'safety.json');samples=list(readrows(f))
        must(len(samples)==safe['samples']and safe['resources']==sha(f)and safe['save_unchanged']and
             safe['original_binaries_unchanged']and safe['no_clients']and not safe['faults']and
             all(sha(h/k)==value for k,value in proof_run['receipts'].items()),'resources')
        meta=read(h/'launch-window.json');entries=meta['entries']
        must(meta['depth']==depth and len(entries)==w and all(p['completed']and 0<p['unready']<=depth for p in entries),'actual starts')
        before=read(h/'preflight.json')['facts']
        lanes=[]
        for i in range(1,w+1):
            slot=h/('slot%02d'%i);ready=slot/'ready.json';t=read(ready);place=read(slot/'placement.json')
            series=[v['processes'][str(i)]for v in samples if str(i)in v['processes']]
            must(series and sorted(place['actual'])==m.cpus(study['topology'],'group',i)and
                 t['isolated']and t['at_ready']['pid']==t['pid'] and all(q['pid']==t['pid']for q in series),'process')
            peak=max(q['peak_private']for q in series)
            must(peak<=v['peak']+.011 and t['at_ready']['peak_private']<=peak+.011,'peak')
            lanes.append(dict(identity=sha(ready),title=t['at_ready']['private'],title_peak=t['at_ready']['peak_private'],
                peak=peak,complete=bool(v['lanes'][i-1]['frames']==sig['frames']and v['lanes'][i-1]['terminal']=='budget')))
        low=lambda k:min(q[k]for q in samples)
        yield dict(identity=sha(receipt),workload=sig,case=case,depth=depth,lanes=lanes,width=w,source=sha(path),
            log=sha(f),initial={k:before[k]for k in ('free','available','limit')},matched=bool(table['approved_for_comparison']),
            longest_sample_s=max(x['sample_interval']for x in samples),minimum_commit=low('available'),minimum_physical=low('free'),
            minimum_gpu=low('gpu_free'),minimum_os=low('system_disk'),warnings=sum(bool(x['pressure']or x['early'])for x in samples),
            page_change=max(x['page_total']for x in samples)-low('page_total'))
def summarize(m,names):
    by=defaultdict(list);seen=set()
    for name in names:
        for row in records(m,name):
            must(row['identity']not in seen,'one observation per startup')
            seen.add(row['identity']);by[row['case'],row['depth']].append(row)
    must(set(by)=={(c,d)for c in ('tree','hero')for d in (1,3)},'coverage')
    output=[]
    for (case,concurrent),groups in sorted(by.items()):
        estimate=bound(groups,concurrent);test=check_actual(estimate,groups)
        output.append(dict(case=case,depth=concurrent,bound=estimate,groups=groups,test=test))
        print(case,concurrent,estimate,test)
    return output
def save(m,label,names):
    e=m.envroot('SKUL_EVIDENCE')
    design=next((e/'方法').glob('191-*.md'))
    data=summarize(m,names)
    source={k:sha(ROOT/k)for k in ('launch_impact.py','overlap_launch.py','phase_history.py','phase_forecast.py')}
    d=m.envroot('SKUL_LAB')
    result=dict(schema='title-phase-audit/v1',plan=sha(design),groups=data,source=source,basis=list(names),
         application=sha(d/'builds/pureclock26/bin/SkulGym.dll'),engine=sha(d/'content/UnityPlayer.dll'),
         workloads={c:m.donor(c)for c in ('tree','hero')},
         valid=all(r['test']['supported']for r in data),driver=m.generator(),hardware=m.layout(),
         scope='Fixed short work, identical title loading policy for each class. Retrospective, no launched clients or estimated savings in private allocation.')
    dst=e/'核验'/(m.slug(label)+'.json')
    if dst.exists():must(read(dst)==result,'recalculation')
    else:m.save(dst,result)
    print('ELIGIBLE',result['valid'])
if __name__=='__main__':save(connect(*sys.argv[1:3]),sys.argv[3],sys.argv[4:])
