"""Explicit one-client research sampling. No original training file or policy is writable."""
from __future__ import annotations
import argparse,json
from engine_run import here,read,sha,slug,run,envroot,must,validate_options

def settings(choice):
    profile=read(here/'research-profile.json')
    must(profile['formal_training']is False and profile['full_game_qualified']is False,'research only')
    must(choice in ('load','map','required'),'pacing')
    seed=profile['timing']['settings']
    needed={'LAB_CALLBACKS':'1','LAB_QUERY':'guarded','LAB_CLOCK':'simulation','LAB_INDEX':'off',
            'LAB_DETAIL':'1','LAB_RANDOM':'1','LAB_BOOT':'bounded','LAB_BOOT_FIRST':'30','LAB_BOOT_LAST':'480','LAB_WAIT_FOR':'load'}
    must(seed==needed,'profile drift')
    if choice=='required':
        from async_wait_plan import arm
        return arm('required')
    return dict(seed,LAB_WARM='1',LAB_MEMORY='1',LAB_CONTINUITY='both',LAB_UNSCALED_CARRY='1',LAB_WAIT_FOR=choice)

def configure(name,build,case,frames,episodes,pacing):
    must(60<=frames<=120000 and 1<=episodes<=40,'bounded session')
    opt=argparse.Namespace(label=slug(name),build=slug(build),case=slug(case),mode='auto',threads=1,
        tape=None,slots=1,repeats=episodes,frames=frames,batch=960,timeout=900,emit=False,panel=None,envelope=None,extra=settings(pacing))
    validate_options(opt)
    return opt

def check_build(opt):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    folder=d/'builds'/opt.build
    manifest=read(folder/'manifest.json')
    must(folder.resolve()==folder and manifest['build']==opt.build and manifest['dll']==sha(folder/'bin/SkulGym.dll'),'build integrity')
    must({'InputCheck.cs','ClockEpoch.cs','SimulationClock.cs','QueryPolicy.cs','CallbackWatch.cs','HeapWatch.cs'}<=set(manifest['sources']),'use a session build')
    must(all(sha(folder/'src'/k)==v for k,v in manifest['sources'].items()),'source changed')
    must(manifest['controller']==sha(e/'基准/controller.json'),'controller drift')
    if 'JournalProbe.cs'in manifest['sources']:
        from journal_trial import options as cost_options
        must(opt.repeats==1 and opt.extra in [cost_options(k)for k in ('original','check','text','file','both')],'use the single-client appraisal interface for this build')
    if opt.extra.get('LAB_REQUEST_PACE')=='pace':
        must('PendingObservation.cs'in manifest['sources']and (folder/'calls.json').is_file(),'use build-service --requests')
        call_map=read(folder/'calls.json')
        must(call_map['library']==manifest['dll']and call_map['base']==sha(here/'support/PendingObservation.cs.in'),'request observer version')
    if (folder/'calls.json').is_file():
        evidence=read(folder/'calls.json')
        if 'stamp'in evidence:
            must(evidence['stamp']==manifest['sources']['InputCheck.cs']and
                 evidence['input_library']==sha(d/'content/Skul_Data/Managed/InControl.dll')and
                 evidence['time_audit']==sha(here/'press_contract.py'),'native time probe binding')
    must(opt.case in read(e/'基准/design02.json')['cases']and not(e/'实验'/opt.label).exists(),'new run and known starting condition required')
def start(opt,boundary='fresh'):
    check_build(opt)
    if opt.repeats>1 and boundary=='fresh':
        from isolated_collection import collect
        return collect(opt,report)
    must(boundary in ('fresh','reuse'),'episode policy')
    run(opt)
    return audit(opt.label)

def report(tag):
    from key_review import analyze
    from time_review import Trace
    from service_review import service
    from reset_review import check_run
    from unscaled_review import run as unscaled
    from use_review import single
    root=envroot('SKUL_EVIDENCE')/'实验'/slug(tag)
    opts=read(root/'manifest.json')['options']
    with_demand=opts['extra'].get('LAB_REQUEST_PACE')=='pace'
    method='required'if with_demand else opts['extra']['LAB_WAIT_FOR']
    must(opts['extra']==settings(method)and opts['mode']=='auto'and opts['slots']==1,'unexpected invocation')
    if with_demand:
        from poll_service import sidecar
        catalog=read(envroot('SKUL_LAB')/'builds'/slug(opts['build'])/'calls.json')
        must(catalog['library']==read(root/'slot01/admission.json')['dll'],'request observation identity')
    q,epochs=service(root)
    from session_health import lane
    health=lane(root/'slot01',len(epochs),False)
    from press_service import observe,resolve
    clock_reports=[]
    u=unscaled(tag);restarts=check_run(root)
    rows=[];prev=None;last=None;errors=[]
    for i,ep in enumerate(epochs):
        h=root/'slot01';t=Trace(h,i)
        clock_reports.append(observe(t))
        r=analyze(t,prev);prev=r['epoch']
        use,last=single(h,i,last)
        wait=sidecar(t,i,catalog,True)if with_demand else None
        if wait and wait['extra_s']>r['wait_s']+.0001:errors.append(['request timing',i])
        if r['unresolved']:errors.append(['binding',i])
        if r['why']=='no progress':errors.append(['no progress',i])
        if use['predicted_errors']:errors.append(['interaction clock',i])
        rows.append(dict(episode=i,actual=t.num,terminal=t.end['terminal'],last_room=r['room'],chapter=r['chapter'],
             request_audit=wait,reason=r['why'],raw_edge_mismatches=r['raw_discrepancies'],observed_clears=r['cleared_ticks'],
             unexplained=r['unresolved'],first_room3=use['first_room3'],first_enemy=use['enemy'],key_time_rejections=use['flags'][2],
             clock_gap_s={k:prev[k]for k in ('policyGap','managedGap','unscaledGap')}if i else None,
             pre_action_differences=restarts['rows'][i]['aligned'],
             first_sample_differences=restarts['rows'][i]['changed_compact_vs_cold']))
    if with_demand and 'stamp'in catalog:must(all(x is not None for x in clock_reports),'native timestamp fields absent')
    recorded=resolve(clock_reports,u['counts'])
    if recorded['within_errors']:errors.append(['double press','within_errors'])
    for ident in ['across_prediction_errors','across_negative','double_without_new_press','negative_within']:
        if u['counts'][ident]:errors.append(['double press',ident])
    if q['controlled_inputs']!=q['callback_count']:errors.append(['callback coverage'])
    if any(t['kind'].endswith('IndexOutOfRangeException')for t in health['events']):errors.append(['engine index exception'])
    if opts['case']in ('castle','mirror')and not health['attributed']:errors.append(['log episode attribution'])
    if q['sentinels']['query_faults']:errors.append(['typed search'])
    if q['resources']['pressure']:errors.append(['admission reserve'])
    return dict(tag=tag,formal_training_allowed=False,mode='bounded_engineering',pacing=method,
       input_count=q['controlled_inputs'],frames_per_second=q['effective_active_hz'],scaled_time_ratio=q['logic_speed'],
       including_startup=q['inclusive_hz'],latency_us=q['pacing_us'],active_cpu_per_10000=q['active_cpu_10k'],
       fixed_steps=q['fixed_steps'],frame_end=q['callback_count'],pressure_minimum_mib=q['resources']['minimum'],
       peak_private_mib=q['resources']['peak_private'],timers=u['counts'],press_timing=recorded,queries=q['sentinels'],sampling_issues=errors,
       native_warnings=health['types'],engine_log_has_exceptions=bool(health['events']),
       starts_with_distinct_rng=restarts['distinct_initial_rng'],episodes=rows,
       scope='Descriptive engine sampling only. Input checks do not establish gameplay equivalence or an independent, identical initial world.')

def audit(tag):
    from isolated_collection import grouped
    obj=grouped(tag,report)
    print(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False))
    must(not obj['sampling_issues'],'review diagnostics before further sampling')
    return obj
