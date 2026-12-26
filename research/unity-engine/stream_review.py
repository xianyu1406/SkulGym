"""Decompose the throughput of ephemeral optimization using completed fresh-sample trials.
Reject reconstructed counts, differing start parameters and dropped terminal observations.
"""
from engine_run import *
from collections import defaultdict,Counter
from scratch import recording_root

def total(rows):
    sums={k:sum(r[k]for r in rows)for k in ('frames','raw_samples','eligible','updates','active','total_seconds','verification','actor_interval',
              'drain','extracts','optimizer','python_cpu','learner_cpu')}
    n,raw,elig,cold,active=[sums[k]for k in ('frames','raw_samples','eligible','total_seconds','active')]
    must(n>=raw>=elig>0 and cold>=active>0,'invalid denominator')
    result0=dict(segments=len(rows),counts=sums,inputs_hz=n/active,records_per_input=raw/n,eligible_fraction=elig/raw,
          usable_per_input=elig/n,active_hz=elig/active,inclusive_hz=elig/cold,including_offline_check=elig/(cold+sums['verification']),
          terminal=Counter(z['terminal']for z in rows),max_queue=max(r['max_unconsumed_samples']for r in rows))
    must(math.isclose(result0['inputs_hz']*result0['records_per_input']*result0['eligible_fraction'],result0['active_hz']),'decomposition')
    return result0
def compare(rows,a,b):
    left=[q for q in rows if q['arm']==a];right=[q for q in rows if q['arm']==b]
    must(len(left)==len(right)==2,'paired collection')
    actual=total(left);ref=total(right)
    values={k:actual[k]/ref[k]for k in ['inputs_hz','records_per_input','eligible_fraction','usable_per_input','active_hz','inclusive_hz']}
    signatures={}
    for k in ('actions','samples','scratch_hash'):
        distinct={q[k]for q in left+right}
        signatures[k]=dict(distinct=len(distinct),all_equal=len(distinct)==1)
    must(not signatures['samples']['all_equal']or signatures['scratch_hash']['all_equal'],'same samples but different final ephemeral parameters')
    return dict(ratios=values,identity=signatures)
def inspect(e,source):
    root=e/'核验'/slug(source);summary=read(root/'totals.json');initial=read(root/'updates.json')
    observations=read(root/'scope.json');version=e/'work'/(source+'-versions.json');actor=e/'work'/(source+'.json')
    must(observations['version']==sha(version)and not observations['output_weights_written']and
         summary['registry']==sha(actor)and summary['analysis']==sha(here/'pipeline_plan.py'),'source')
    events=[]
    for p in initial:
        label=p['tag'];h=e/'实验'/slug(label);m=read(h/'micro.json')
        config=read(h/'manifest.json');z=recording_root(h/'slot01',config['options']['extra'])
        must(p['replayed']==sha(h/'micro.json')and config['behavior']=='frozen'and m['initial']==p['initial']and m['batch']==512 and
            m['controller']==read(version)['forecast']and m['scratch_hash']==p['final']and m['source_hash']==p['sources'],'verification')
        data=observations['series'][label];must(data['mask']==sha(z/'actions.bin')and data['inputs']==m['frames']and
                  data['eligible']==m['eligible']and data['sample']==m['source_hash'],'independent counts')
        must(m['updates']==math.ceil(m['eligible']/m['batch']) and m['raw_samples']*224==(z/'experience.f32').stat().st_size,'unaccounted sample')
        must(math.isclose(m['active'],m['actor_interval']+m['drain'],abs_tol=1.e-6),'interval coverage')
        events.append(dict(m,tag=label,arm=p['arm'],case=p['case'],actions=data['mask'],samples=sha(z/'experience.f32'),
                           pressure=data['pressure'],max_private=data['private_mib']))
    must(len({z['initial']for z in events})==1,'different heads')
    groups={};blocks=defaultdict(dict)
    for key in sorted({z['case']for z in events}):
        group=[z for z in events if z['case']==key]
        groups[key]={i:total([q for q in group if q['arm']==i])for i in range(4)}
        for a,b in [(1,0),(2,1),(2,0),(3,2)]:
            blocks[key][f'{a}_{b}']=compare(group,a,b)
    totals={k:total([x for x in events if x['arm']==k])for k in range(4)}
    for k,v in totals.items():
        y=summary['arms'][str(k)]
        must(math.isclose(y['samples_per_second'],v['active_hz'])and y['updates']==v['counts']['updates'],'reported totals')
    return dict(proof=sha(root/'updates.json'),config=sha(version),events=events,totals=totals,groups=groups,ratios=blocks,
              issues=observations['not_qualified'])
def check(first,second,out):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    a=inspect(e,first);b=inspect(e,second)
    combined=a['events']+b['events']
    must(len(combined)==32 and len({x['tag']for x in combined})==32 and len({x['initial']for x in combined})==1,'coverage')
    proof=sha(d/'stage9b/models/forecast.json')
    must({q['controller']for q in combined}=={proof},'actor changed')
    save(e/'核验'/(slug(out)+'.json'),dict(arms={first:a,second:b},frozen=proof,code=sha(Path(__file__)),all_work=total(combined),
         scope='Counts combined for costs only. Arm configurations and workloads differ between studies. Processing speed is partly due to the number of opportunities. No changes to the actor or original optimizer state.'))
    for label,v in [(first,a),(second,b)]:
        print(label,len(v['events']),v['issues'],[round(q['active_hz'],2)for q in v['totals'].values()])
    print('TOTAL',total(combined)['counts'])
if __name__=='__main__':check(*sys.argv[1:4])
