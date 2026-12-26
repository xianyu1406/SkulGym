"""Derive de-identified triplet inputs from the certified original-game group."""
from balanced_runs import MEASURES, ensure, rebuild
from placement_matrix import treatments
from engine_run import envroot, read, save, sha, here, slug
from pathlib import Path
import sys, math

def export(name, phase, destination):
    root=envroot('SKUL_EVIDENCE')
    folder=root/'核验'
    source=folder/(slug(name)+'_report.json')
    effect=folder/(name+'_effect.json')
    trial=read(source); controls=read(effect)
    arms=treatments(phase)
    ensure(trial['approved_for_comparison'] and trial['study']==name and
           controls['source']==sha(source) and controls['labels']==[list(x)for x in arms], 'evidence')
    ordered=[];count=set()
    for j,t in enumerate(trial['runs']):
        sig=t['signature'];arm=arms.index((sig['placement'],sig['setting']))
        frame=controls['raw'][str(j//3)][str(arm)]
        metric=t['measurements']
        q=root/'work'/(name+'-receipts')/(t['label']+'.verified.json')
        ensure(t['label']==frame['tag'] and t['sha']==sha(q) and t['sha']not in count, 'receipt')
        count.add(t['sha'])
        ensure(metric['inputs']==metric['steps']==metric['callbacks'] and
               not metric['alarms']and not metric['page_growth']and metric['finished'], 'native coverage')
        ensure(metric['inputs']==t['width']*sig['frames'] and
               metric['rate']==frame['hz']and metric['cold']==frame['inclusive'] and
               metric['cpu_per10k']==frame['cpu'] and metric['peak']==frame['peak'] and
               metric['aggregate_peak']==frame['group'] and frame['case']==sig['case'] and
               all(metric[k]==frame[k] for k in ('mean','p95','p99')), 'measurement')
        ordered.append(dict(id=t['sha'],arm=arm,case=frame['case'],agreement=frame['agreement'],
           frames=metric['inputs'],callbacks=metric['callbacks'],**{k:frame[k]for k in MEASURES}))
    names=[a if phase=='locality'else b for a,b in arms]
    ensure(len({t['width']for t in trial['runs']})==1,'mixed concurrency')
    output=dict(schema='balanced-engine/1',arms=names,rows=ordered,width=trial['runs'][0]['width'],
        scope='Same original game, fixed inputs. Repeated blocks, two scenes only. Omission ranges are sensitivity diagnostics, not confidence intervals.',
        sources=dict(trial=sha(source),control=sha(effect),code=sha(Path(__file__)),analysis=sha(here/'balanced_runs.py')))
    result=rebuild(output)
    for j in (1,2):
        for k,old in controls['ratios'][str(j)].items():
            ensure(result['effects'][k][j-1]['ratios']==old['blocks']and
               math.isclose(result['effects'][k][j-1]['mean_ratio'],old['ratio'],rel_tol=1e-12),'unmatched effect')
    save(destination,dict(output,result=result))
    print('exported',sha(destination),result['frames'])

if __name__=='__main__':
    export(sys.argv[1],sys.argv[2],Path(sys.argv[3]))
