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
def configure(tag,build,case,n,condition,extended=False):
    from sample_lab import configure as single
    must(condition in ARMS,'unknown intervention')
    must(type(n)is int and 60<=n<=288000,'finite control budget')
    if n<=120000:
        v=single(tag,build,case,n,1,'required')
    else:
        # This is the one-client experiment used in the longer chapter comparison,
        # with exactly its timeout, batch, options and live resource checks.
        import argparse
        must(extended is True and case in ('castle','mirror'),'use --long-window with a castle start for extended study')
        v=argparse.Namespace(label=slug(tag),case=slug(case),build=slug(build),mode='auto',
             frames=n,repeats=1,slots=1,threads=1,batch=960,timeout=2100,tape=None,emit=False,panel=None,envelope=None)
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
       scope='One closed displayless game segment. No full-world equivalence, success-rate or training validation. A log-free run does not test file throughput.')
    if m['case']['type']=='castle'and not m['case']['practice']:
        start=read(root/'slot01/e000/entry.json');end=read(root/'slot01/e000/latest.json')
        if start.get('difficulty')==-1:
            from event_receipts import single
            s['normal_ending']=single(envroot('SKUL_EVIDENCE'),key)
        elif start.get('difficulty')==10:
            from mirror_check import classify
            s['mirror_receipt']=classify(start,end)
        s['observed_game_seconds']=end.get('playSeconds',0)-start.get('playSeconds',0)
    print(json.dumps(s,allow_nan=False,indent=2,ensure_ascii=False))
    must(s['delivery_and_resources_ok'],'see preserved incident details')
    return s
def sample(tag,build,case,frames,variant,extended=False):
    z=configure(tag,build,case,frames,variant,extended);validate(z)
    run(z);return audit(z.label)
