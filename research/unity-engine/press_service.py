"""Optional input-library time observer. Preserve legacy diagnostics even on agreement."""
from engine_run import envroot,sha,here,slug,save,read,must
from press_contract import audit
from collections import Counter

def generate(tag,inventory):
    from press_witness import inject
    from build_probe import make
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    q=e/'核验'/(slug(inventory)+'.json');v=read(q)
    must(v['scanner']==sha(here/'scan_waits.py')and v['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'program identity')
    folder=make(slug(tag),lambda b:inject(b,v))
    save(folder/'calls.json',dict(source=sha(q),generation=sha(here/'build_wait_probe.py'),sequence=v['selected'],
         library=sha(folder/'bin/SkulGym.dll'),base=sha(here/'support/PendingObservation.cs.in'),
         observer=sha(here/'press_witness.py'),time_audit=sha(here/'press_contract.py'),
         input_library=sha(d/'content/Skul_Data/Managed/InControl.dll'),stamp=sha(folder/'src/InputCheck.cs')))
def observe(t):
    from verify_press_contract import stream
    from time_review import table
    fields={'pressedAt'+str(i)for i in range(18)}
    if not fields.intersection(t.columns):return None
    must(fields<=set(t.columns),'partial press observer')
    meta=t.slot/('epoch-'+t.folder.name[1:]+'.tsv')
    a=table(meta)
    must(a['frames']==t.num and t.spec['options']['extra']['LAB_CLOCK']=='simulation','timebase')
    if not t('pressed').any():return dict(counts={},sensitivity={},tested=False,complete=False)
    return audit(stream(t),threshold=.5,precision='binary32',inclusive=False,origin=float(a['unscaledStart']),frequency=60)
def resolve(reports,legacy):
    measured=[x for x in reports if x is not None]
    must(len(measured)in (0,len(reports)),'time measurement changed between episodes')
    prior=legacy.get('within_errors',0)
    if not measured:return dict(method='historical reconstruction',within_errors=prior,reconstructed_errors=prior)
    counts=Counter();sensitivity=Counter()
    for q in measured:
        counts.update(q['counts']);sensitivity.update(q['sensitivity'])
    must(counts['pairs']==legacy.get('within',0),'reconstructed pair count differs')
    complete=counts['classified']==counts['pairs']and counts['pairs']>0
    if complete:must(sensitivity['step_first_flag']==prior,'reconstructed errors differ')
    issue=counts['flag_mismatch']+counts['backwards']+counts['unknown_interval']+counts['unlabelled_interval']
    return dict(method='recorded per-key timestamp',covered=complete,counts=dict(counts),sensitivity=dict(sensitivity),
          within_errors=issue,reconstructed_errors=prior,scope='Measured within-segment pairs only. Keep the existing cross-episode, key-clear and negative-time checks.')
