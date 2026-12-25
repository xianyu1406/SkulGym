"""Explicitly opt in to bounded research profiles with transaction integrity checks.
The ordinary sampler, control model and formal study remain unchanged.
"""
from engine_run import envroot,here,slug,sha,read,save,must,run,validate_options
from journal_trial import inject,options
from build_probe import make

ARMS=('original','check','text','file','both')
def generate(tag,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    file=e/'核验'/(slug(inventory)+'.json');v=read(file)
    must(v['scanner']==sha(here/'scan_waits.py')and v['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'program identity')
    b=make(slug(tag),lambda folder:inject(folder,v))
    m=read(b/'manifest.json')
    save(b/'calls.json',dict(source=sha(file),generation=sha(here/'build_wait_probe.py'),sequence=v['selected'],
       library=m['dll'],base=sha(here/'support/PendingObservation.cs.in'),predicate=m['sources']['PredicateAudit.cs'],
       journal_probe=m['sources']['JournalProbe.cs'],controller=m['controller'],assembly=sha(b/'src/Valuation.cs')))
def configure(tag,build,case,n,condition):
    from sample_lab import configure as single
    must(condition in ARMS,'unknown intervention')
    v=single(tag,build,case,n,1,'required')
    v.extra=options(condition)
    validate_options(v)
    return v
def validate(z):
    from sample_lab import check_build
    check_build(z)
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');folder=d/'builds'/slug(z.build)
    info=read(folder/'calls.json');b=read(folder/'manifest.json')
    must(info.get('controller')==sha(e/'基准/controller.json') and info.get('predicate')==b['sources'].get('PredicateAudit.cs')==sha(here/'support/PredicateAudit.cs.in')
        and info.get('journal_probe')==b['sources'].get('JournalProbe.cs')==sha(here/'support/JournalProbe.cs.in')
        and info.get('assembly')==b['sources']['Valuation.cs'],'instrumented build required')
    must(z.slots==z.repeats==1 and z.mode=='auto'and not z.tape and z.extra in [options(k)for k in ARMS],'one fresh segment')
def audit(key):
    from journal_review import check
    import json
    root=envroot('SKUL_EVIDENCE')/'实验'/slug(key)
    m=read(root/'manifest.json');z=m['options']
    must(z['slots']==z['repeats']==1 and z['mode']=='auto'and z['threads']==1,'autonomous single client')
    names=[k for k in ARMS if z['extra']==options(k)]
    must(len(names)==1,'unrecognised controls')
    proof=read(root/'slot01/admission.json')
    b=envroot('SKUL_LAB')/'builds'/slug(z['build']);calls=read(b/'calls.json')
    must(calls['library']==proof['dll']==sha(b/'bin/SkulGym.dll')and calls['controller']==sha(envroot('SKUL_EVIDENCE')/'基准/controller.json'),'engine identity')
    r=check(root,names[0],calls['library'])
    s=dict(formal_training_allowed=False,episode=r,delivery_and_resources_ok=not any(r['issues'].values()),
       appraisal_observed=r['appraisal'].get('with_contexts',0)>0,transaction_observed=r['transactions']['n']>0,
       scope='One closed displayless game segment. No full-world, game-win or training validation. A log-free run does not test file throughput.')
    print(json.dumps(s,allow_nan=False,indent=2,ensure_ascii=False))
    must(s['delivery_and_resources_ok'],'see preserved incident details')
    return s
def sample(tag,build,case,frames,variant):
    z=configure(tag,build,case,frames,variant);validate(z)
    run(z);return audit(z.label)
