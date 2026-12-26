"""User entry point for reproducible, finite engineering runs only."""
from __future__ import annotations
from engine_run import *
from capacity import survey
from verify_bundle import verify

def profile(name):
    # No default substitution into existing workloads. The new candidate is
    # enabled only by the explicit research profile in an independent directory.
    cfg=read(here/'research-profile.json')
    must(cfg['purpose']=='bounded-engineering' and cfg['formal_training']is False,'profile')
    if name not in ('baseline','measured','timing'):raise ValueError('profile name')
    result=cfg[name]
    must(result['jobs']in (0,1) and result['settings'].get('LAB_CALLBACKS')=='1','telemetry')
    return result

def run_demo(a):
    validate=profile(a.profile)
    lab=envroot('SKUL_LAB');root=envroot('SKUL_EVIDENCE')
    meta=read(lab/'builds'/slug(a.build)/'manifest.json')
    required={'BenchCore.cs','QueryPolicy.cs','CallbackWatch.cs','TransitionPace.cs','CollectorTrial.cs','Pilot.cs'}
    must(required<=set(meta['sources']),'use the integrated build')
    start=read(root/'基准/design02.json')['cases'][slug(a.case)]
    must(60<=a.frames<=120000,'engineering input budget')
    tape=None;steps=a.frames
    if a.from_run:
        p=root/'实验'/slug(a.from_run)
        old=read(p/'manifest.json');z=read(p/'safety.json')
        must(old['options']['mode']=='auto'and old['case']==start and z['no_clients']and z['save_unchanged']and
            z['original_binaries_unchanged']and not z['faults'],'unverified input source')
        t=read(p/'timing.json')
        path=p/'slot01/actions.bin'
        must(path.resolve()==path and path.stat().st_size==4*t['frames'],'recording path')
        tape=str(path);steps=min(t['frames'],steps)
        replay_mask(path,steps)
    must(not(root/'实验'/slug(a.tag)).exists(),'existing result')
    opts=argparse.Namespace(label=a.tag,case=a.case,mode='full'if tape else'auto',frames=steps,threads=validate['jobs'],
             tape=tape,slots=1,repeats=1,batch=960,timeout=600,emit=False,extra=validate['settings'],build=a.build,panel=None,envelope=None)
    run(opts)
    report(a.tag)
def report(tag):
    from time_review import Trace,launch_record
    from contact_review import proof
    from verify_queries import typed,pooled
    from evidence import result
    root=envroot('SKUL_EVIDENCE')/'实验'/slug(tag)
    m=result(root);must(m['slots']==1 and len(m['content'])==1,'use service_review for multi-session logs')
    t=Trace(root/'slot01');q=launch_record(t)
    must(proof(t.slot)['complete'],'callback')
    guards=[u for u in (typed(t.slot,0),pooled(t.slot,0))if u]
    must(not any(v['total']['faults']for v in guards),'search fallback')
    print(json.dumps(dict(run=tag,inputs=t.num,mode=t.end['mode'],workers=t.layout['workers'],frames_per_second=m['rate'],
          inclusive_hz=m['cold_rate'],logic_seconds_per_second=q['logic_rate'],checks=q['checks'],private_mib=m['resource']['peak_private'],
          limits_mib=m['resource']['minimum'],frame_p95_us=q['p95_us'],frame_p99_us=q['p99_us'],
          counters=[x['total']for x in guards],terminal=t.end['terminal'],training_authorized=False),indent=2))
def compare(a,b):
    from time_review import Trace,intrinsic
    root=envroot('SKUL_EVIDENCE')/'实验'
    x=Trace(root/slug(a)/'slot01');y=Trace(root/slug(b)/'slot01')
    must(x.spec['case']==y.spec['case']and sha(x.slot/'start.json')==sha(y.slot/'start.json'),'different entry')
    d=intrinsic(x,y)
    print(json.dumps(dict(prefix=d['common'],coverage=d['coverage'],first_difference=d['first'],differences=d['groups'],
          end_equal=d['end'],same_termination=d['terminal'],rate_ratio=y.end['rate']/x.end['rate'],
          note='One comparison; never proof of full equivalence.'),indent=2))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest='action',required=True)
    for k in ('verify','capacity'):subs.add_parser(k)
    b=subs.add_parser('build');b.add_argument('name')
    r=subs.add_parser('run');r.add_argument('tag');r.add_argument('--build',required=True)
    r.add_argument('--case',default='tree');r.add_argument('--frames',type=int,default=2400)
    r.add_argument('--profile',choices=['baseline','measured','timing'],required=True)
    r.add_argument('--from-run',help='Choose a previous autonomous lab run as fixed input')
    c=subs.add_parser('compare');c.add_argument('first');c.add_argument('second')
    i=subs.add_parser('report');i.add_argument('tag')
    sb=subs.add_parser('build-service');sb.add_argument('name')
    sb.add_argument('--requests',action='store_true',help='Observe original resource-completion flags in this private assembly')
    sb.add_argument('--native-press',action='store_true',help='Include async observation and direct per-button press timestamps')
    sm=subs.add_parser('sample');sm.add_argument('tag');sm.add_argument('--build',required=True)
    sm.add_argument('--case',default='castle');sm.add_argument('--frames',type=int,default=24000)
    sm.add_argument('--episodes',type=int,default=2);sm.add_argument('--pacing',choices=['load','map','required'],default='load')
    sm.add_argument('--boundary',choices=['fresh','reuse'],default='fresh',
                    help='Start a fresh process after each segment. Reuse only for failure diagnostics.')
    sr=subs.add_parser('sample-report');sr.add_argument('tag')
    price=subs.add_parser('build-appraisal');price.add_argument('name')
    arm=subs.add_parser('appraisal');arm.add_argument('tag');arm.add_argument('--build',required=True)
    arm.add_argument('--case',default='castle');arm.add_argument('--frames',type=int,default=24000)
    arm.add_argument('--variant',choices=['original','check','text','file','both'],required=True)
    arm.add_argument('--long-window',action='store_true',help='Allow one castle segment up to the measured 288000 control ceiling')
    result=subs.add_parser('appraisal-report');result.add_argument('tag')
    a=p.parse_args()
    if a.action=='build-appraisal':
        from scan_waits import read_calls
        from appraisal_service import generate
        tag=slug(a.name);inventory=slug(tag+'_requests')
        must(not(envroot('SKUL_LAB')/'builds'/tag).exists(),'build directory exists')
        read_calls(inventory);generate(tag,inventory)
    if a.action=='appraisal':
        from appraisal_service import sample
        sample(a.tag,a.build,a.case,a.frames,a.variant,a.long_window)
    if a.action=='appraisal-report':
        from appraisal_service import audit as app_report
        app_report(a.tag)
    if a.action=='verify':verify()
    if a.action=='capacity':
        print(json.dumps(survey(envroot('SKUL_LAB'),envroot('SKUL_EVIDENCE')),indent=2))
    if a.action=='build':
        from build_candidate import make,candidate
        make(slug(a.name),candidate)
    if a.action=='build-service':
        if a.requests or a.native_press:
            from scan_waits import read_calls
            if a.native_press:from press_service import generate
            else:from build_wait_probe import generate
            tag=slug(a.name);inventory=slug(tag+'_requests')
            must(not(envroot('SKUL_LAB')/'builds'/tag).exists(),'build directory exists')
            read_calls(inventory);generate(tag,inventory)
        else:
            from build_cadence import make,observed_only
            make(slug(a.name),observed_only)
    if a.action=='sample':
        from sample_lab import start,configure
        start(configure(a.tag,a.build,a.case,a.frames,a.episodes,a.pacing),a.boundary)
    if a.action=='sample-report':
        from sample_lab import audit
        audit(a.tag)
    if a.action=='run':run_demo(a)
    if a.action=='compare':compare(a.first,a.second)
    if a.action=='report':report(a.tag)
if __name__=='__main__':main()
