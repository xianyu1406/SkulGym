"""Preserve attempted controls. Authorize only the untouched suffix of a finite cohort.
A protected stop is never a terminal state of the game or a complete timing group.
"""
from engine_run import *
from rolling_lab import versions,physical,LANES,WAVES,active_limits,QueueController,preflight,options_for
from rolling_review import verify as closed_group
from streaming_delivery import read_trace
from intake_alignment import verify as aligned
from time_review import Trace,table
from decision_pass import prepare,strict_int,expose
from width_trials import job,decision,steady
from split_review import delivery
from confirmation_review import price
from session_health import lane
from contact_review import proof
from cohort_contract import Segment,combine
from fidelity import tapetest
import gzip,numpy as np,copy

def partial_controller(h):
    f=h/'sample-000';m=h/'meter-000.f64';n=read(f/'latency.json')['frames']
    a,b,seals=read_trace(m)
    must(not a['complete']and not a['errors']and a['n']==n>0 and not b['counts']['native_conflict']and
         a['verified_actions']=='sample-000/actions.bin'and not(h/'e000/result.json').exists(),'partial actual mask history')
    callback=table(h/'callbacks-000.tsv')
    must(callback['callbacks']==callback['frames']==n and not table(h/'query-outcome-000.tsv')['faults'],'measured prefix')
    columns=read(f/'planmeta.json')['columns'].split()
    with gzip.open(f/'ledger.bin.gz')as fp:x=np.frombuffer(fp.read(),'<f4').reshape(-1,len(columns))
    must(len(x)==n and np.array_equal(x[:,columns.index('frame')],np.arange(n)),'partial ledger')
    tokens=np.fromfile(f/'actions.bin','<i4')
    fields=m.with_suffix('.layout').read_text('utf-8-sig').splitlines()[0].split()
    r=np.memmap(m,dtype='<f8',mode='r').reshape(-1,len(fields))
    must(len(r)==n and np.array_equal(x[:,columns.index('sent')],tokens)and np.array_equal(r[:,fields.index('mask')],tokens)and
         np.array_equal(r[:,fields.index('proposed')],tokens),'same input decisions')
    for k in ['held','sampled','pressed']:
        must(np.array_equal(x[1:,columns.index(k)],r[:-1,fields.index(k)]),'control lag')
    live=expose(strict_int(x[:,columns.index('live')]))['fighting']
    must(np.isfinite(x).all(),'observations')
    return dict(inputs=n,eligible=int(live.sum()),ledger=sha(f/'ledger.bin.gz'),callback=callback['callbacks'],
        actual=a,readback=b,seals=seals,terminal=None,proof_range='last control visible in meter, no terminal state packet')

def audit_failure(name,out):
    e=envroot('SKUL_EVIDENCE')
    p=e/'work'/(slug(name)+'.json');s=read(p);w=p.parent/(name+'-receipts');vs=s['assignments']
    must(s['methods']==versions()and len(vs)==6 and s['phase']=='auto'and vs[3]['variant']=='immediate','design')
    intact=[]
    for i in range(3):
        r=closed_group(p,s,i)
        must(r==read(w/(vs[i]['key']+'.checked.json'))and not r['issues'],'complete group')
        intact.append(r)
    root=e/'实验'/vs[3]['key'];safe=read(root/'safety.json')
    rec=w/(root.name+'.json');a=read(rec)
    must(a['source']==sha(p)and a['exit']and all(sha(root/k)==v for k,v in a['evidence'].items())and not(root/'timing.json').exists(),'no terminal cost')
    must(safe['admissions']==1 and safe['no_clients']and safe['original_binaries_unchanged']and safe['save_unchanged']and
         safe['resources']==sha(root/'resources.jsonl'),'closed')
    first=root/'slot01';second=root/'slot02'
    must(read(first/'exit.json')['code']is None and not any((first/k).exists()for k in
         ['player.log','admission.json','ready.json','sample-000','e000'])and not list(first.glob('meter-*.f64')),'first path unused')
    must(not any((root/('slot%02d'%i)).exists()for i in range(3,7))and
         all(not(e/'实验'/row['key']).exists()and not(w/(row['key']+'.json')).exists()for row in vs[4:]),'remaining starts unused')
    last=read(second/'exit.json')
    must(last['code']==0 and last['profile_same']and last['removed']and last['exited']and not last['forced'],'graceful protective stop')
    must(read(second/'admission.json')['dll']==s['program'],'actor')
    flags=list(root.glob('denied-*.json'));must(len(flags)==1,'one primary refusal')
    d=read(flags[0]);points=d['evidence']['attempts']
    must(d['slot']==1 and d['why']==['reserve swing']and len(points)==33 and
         all(q['bounds']['reasons']==['reserve swing']and not q['issue']for q in points),'reason')
    actual=partial_controller(second)
    remaining={str(i):([1,3,4,5,6]if i==3 else list(range(1,7)))for i in (3,4,5)}
    margins=[q['bounds']['commit']-1408 for q in points]
    r0=dict(root=root.name,monitor=sha(root/'safety.json'),receipt=sha(rec),blocked=sha(flags[0]),initial=read(root/'preflight.json')['facts']['available'],
         samples=len(points),low=min(q['sample']['available']for q in points),minimum_margin=min(margins),maximum_margin=max(margins),
         wall=a['seconds'],active_before_exit=actual,used=2,role=vs[3]['variant'])
    file=e/'核验'/(slug(out)+'.json')
    save(file,dict(plan=sha(p),program=s['program'],code=sha(Path(__file__)),intact=intact,interruption=r0,untouched=remaining,
        scope='An interrupted observed prefix remains separately charged. Five never-run assignments in that group are not a replacement timing cohort.'))
    print('PAUSED',r0['initial'],r0['samples'],r0['minimum_margin'],r0['maximum_margin'],actual['inputs'],actual['eligible'],remaining)

def plan(name,report,out):
    e=envroot('SKUL_EVIDENCE')
    original=e/'work'/(slug(name)+'.json');s=read(original)
    f=e/'核验'/(slug(report)+'.json');q=read(f)
    must(q['plan']==sha(original)and s['methods']==versions()and q['code']==sha(Path(__file__))and time.time()<s['until'],'old evidence')
    a=copy.deepcopy(s);old=a['assignments']
    for i in (3,4,5):
        prior=old[i];key=slug(out+'_'+str(i).zfill(2))
        old[i]=dict(key=key,variant=prior['variant'],args=[key,*prior['args'][1:]])
        must(not(e/'实验'/prior['key']).exists()if i>3 else read(e/'实验'/prior['key']/'safety.json')['no_clients'],'previous attempt')
        must(not(e/'实验'/key).exists(),'new label')
    a.update(issued=stamp(),origin=name,source=sha(original),recovery_source=report,recovery_seal=sha(f),
        selection=q['untouched'],recovery=sha(Path(__file__)),
        criteria='Only previously unstarted seats. Five separate cold clients continue one incomplete block. Its interrupted timing is not compared with complete groups. Unstarted two entire cohorts keep the original mode, timing and checks.')
    save(e/'work'/(slug(out)+'.json'),a);print('ASSIGNED',a['selection'])

def verify_assignment(p,s):
    e=envroot('SKUL_EVIDENCE')
    prior=e/'work'/(slug(s['origin'])+'.json');q=read(prior);r=e/'核验'/(slug(s['recovery_source'])+'.json')
    must(sha(r)==s['recovery_seal'] and sha(prior)==s['source']and read(r)['untouched']==s['selection']and
         s['recovery']==sha(Path(__file__))and versions()==s['methods']==q['methods'],'immutable records')
    must(s['selection']=={'3':[1,3,4,5,6],'4':[1,2,3,4,5,6],'5':[1,2,3,4,5,6]},'no reissue')
    for k in ('until','program','inventory','base','phase','width','rounds','study','prior','commission'):
        must(q[k]==s[k],'no setting drift')
    for i,item in enumerate(s['assignments']):
        before=q['assignments'][i];must(before['variant']==item['variant']and before['args'][1:]==item['args'][1:],'allocation')
        if i<3:must(item==before,'closed labels')
        if i>3:must(not(e/'实验'/before['key']).exists(),'old submission')
    stop=read(r)['interruption'];h=e/'实验'/slug(stop['root'])
    must(sha(h/'safety.json')==stop['monitor']and partial_controller(h/'slot02')==stop['active_before_exit']and
        not(h/'slot01/admission.json').exists()and not any((h/('slot%02d'%i)).exists()for i in range(3,7)),'untouched suffix')

def tail(name):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');p=e/'work'/(slug(name)+'.json');s=read(p)
    verify_assignment(p,s)
    a=s['assignments'][3];opt=options_for(a,s,e);extra=1408
    initial=steady(lambda:preflight(e,d,s,opt),lambda:decision(d,e,LANES,extra,opt.frames*WAVES),12,2)
    f=p.parent/(name+'-receipts')/(opt.label+'.intake.json')
    save(f,dict(slot=3,entry=a,plan=sha(p),sample=initial,when=stamp()))
    must(initial['qualified'],'admission')
    h=QueueController(opt.label,LANES);h.until=s['until'];h.extra=extra
    h.disk_forecast=needed_disk(opt.frames,960,1,1)*WAVES
    try:
        save(h.out/'manifest.json',dict(start=stamp(),options=vars(opt),case=h.spec['cases'][opt.case],driver=sha(here/'engine_run.py'),
             queue=sha(Path(__file__)),rounds=WAVES,variant=a['variant'],intake=sha(f),study=sha(p),omitted_consumed_ticket=2))
        h.open()
        must(h.base_page==initial['survey']['readings'][-1]['facts']['page_total'],'paging changed')
        def act(i):
            if i>2:h.next_window(i)
            return client_run(h,i,opt,None)
        records=[]
        with concurrent.futures.ThreadPoolExecutor(max_workers=LANES)as pool:
            for allocation in ((1,),(3,4),(5,6)):
                futures=[pool.submit(act,i)for i in allocation]
                for j in futures:records.append(j.result())
        must([v['slot']for v in records]==s['selection']['3'],'ticket set')
        vals=[v['records'][0]for v in records]
        span=max(r['monotone_end']for r in vals)-min(r['monotone_begin']for r in vals)
        amount=sum(r['frames']for r in vals)
        save(h.out/'timing.json',dict(records=records,interval=span,frames=amount,rate=amount/span,realtime=amount/(60*span),at=stamp(),
             width=LANES,rounds=WAVES,excluded_from_timing_comparison=True))
    finally:h.close()
    must(not h.halted.is_set(),'safety')
    print('CLOSED REMAINDER',opt.label,amount)

def inspect_tail(p,s):
    e=envroot('SKUL_EVIDENCE');a=s['assignments'][3];name=a['key'];h=e/'实验'/name
    notes=p.parent/(p.stem+'-receipts')
    rec=read(notes/(name+'.json'));m=read(h/'manifest.json');z=read(h/'safety.json');r=read(h/'timing.json')
    must(not rec['exit']and rec['source']==sha(p)==m['study']and all(sha(h/k)==v for k,v in rec['evidence'].items()),'tail receipt')
    pay=read(h/'preflight.json');g=Guard();opt=options_for(a,s,e)
    must(m['options']==vars(opt)and m['case']==read(e/'基准/design02.json')['cases']['mirror']and
         m['omitted_consumed_ticket']==2 and m['intake']==sha(notes/(name+'.intake.json'))and
         read(notes/(name+'.intake.json'))['sample']['qualified']and z['admissions']==5 and not z['faults']and
         z['no_clients']and z['save_unchanged']and z['original_binaries_unchanged']and z['resources']==sha(h/'resources.jsonl'),'delivery')
    raw=[json.loads(v)for v in (h/'resources.jsonl').read_bytes().splitlines()]
    must(not(h/'slot02').exists()and not any(v['pressure']or v['early']for v in raw)and
         all(len({physical(int(k)) for k in v['processes']})==len(v['processes'])for v in raw),'no overlap on a physical path')
    maximum=max(len(v['processes'])for v in raw)
    window=[];timeline=[];logs=Counter();controls=0;work=0
    def compute(host,peers):return active_limits(host,peers,g,pay['facts']['page_total'],1408,e.drive[0],needed_disk(38400,960,1,1)*3)
    for seat,reply in zip(s['selection']['3'],r['records'],strict=True):
        home=h/('slot%02d'%seat);t=Trace(home);x=t.facts()['checks'];d=read(home/'admission.json')
        must(d['dll']==s['program']and d['physical_lane']==physical(seat)and reply['slot']==seat and
             reply['records']==[t.end]and aligned(d['paired'],g,compute),'ticket')
        if seat>2:must(read(h/('next-%02d.json'%seat))['accepted'],'successor')
        must(not any(x[k]for k in ('gaps','unread','bind_errors','held_errors','sensor_errors','game_time_errors','proposed_diff')),'game coverage')
        data=prepare(home);meter=delivery(t);l=lane(home,1,False);logs.update(l['types'])
        must(not any(data['alignment'].values())and not any(data['issues'].values())and data['terminal_connected']and
             not any(q for k,q in meter.items()if not k.startswith('raw_'))and not price(t)['appraisal']['invalid']and
             proof(home,0)['complete']and table(home/'callbacks-000.tsv')['callbacks']==t.num and
             not table(home/'query-outcome-000.tsv')['faults'],'readback')
        must(all(sha(t.recording/k)==v for k,v in read(t.folder/'evidence.json')['files'].items()),'episode files')
        tapetest(t,t.recording/'actions.bin')
        useful=data['live']['fighting']['n']
        piece=Segment(physical(seat),t.end['monotone_begin'],t.end['monotone_end'],t.num,useful,t.end['terminal'])
        timeline.append(piece)
        window.append(dict(ticket=seat,time=dataclasses.asdict(piece),ledger=data['ledger'],meter=data['meter'],controls=data['control_path'],
          exit=sha(home/'exit.json'),log=l['version'],terminal=t.end['terminal'],steps=x['fixed_steps'],stalled=l['metrics']['stalled']))
        controls+=t.num;work+=useful
    metrics=combine(timeline,inclusive=z['elapsed'],dispatch=rec['seconds'],expected_width=LANES)
    must(controls==r['frames']==metrics['controls']and work==metrics['usable']and maximum<=LANES,'remaining costs')
    return dict(tag=name,variant=a['variant'],outcomes=Counter(v['terminal']for v in window),parts=window,
        peak_clients=maximum,inputs=controls,usable=work,resource_minimum=min(v['available']for v in raw),
        physical_minimum=min(v['free']for v in raw),wall=rec['seconds'],events=dict(logs),safety=sha(h/'safety.json'),
        scope='Five actually executed clients of one split group. Not eligible for complete timing comparison.')
def run_remainder(name,index):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    must(index in (3,4,5),'untouched group')
    verify_assignment(p,s)
    note=p.parent/(name+'-receipts');note.mkdir(exist_ok=True)
    key=s['assignments'][index]['key']
    for k in range(3,index):
        before=s['assignments'][k]['key']
        must((note/(before+'.checked.json')).is_file(),'finish previous block')
    must(time.time()<s['until']and not(e/'实验'/key).exists()and not list(note.glob(key+'.*')),'never retry issued work')
    print('START',index,key,stamp(),flush=True)
    invoke=[str(here/'queue_recovery.py'),'tail',name]if index==3 else[str(here/'rolling_lab.py'),'one',name,str(index)]
    t=time.perf_counter()
    proc=subprocess.run([sys.executable,'-B','-u',*invoke],cwd=here,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    seconds=time.perf_counter()-t
    (note/(key+'.out')).write_bytes(proc.stdout+proc.stderr)
    h=e/'实验'/key
    save(note/(key+'.json'),dict(exit=proc.returncode,seconds=seconds,source=sha(p),when=stamp(),
        evidence={k:sha(h/k)for k in ('safety.json','timing.json','manifest.json','preflight.json')if(h/k).is_file()}))
    if proc.returncode:
        print('INCOMPLETE',key,(proc.stdout+proc.stderr)[-600:].decode(errors='replace'));return
    report=inspect_tail(p,s)if index==3 else closed_group(p,s,index)
    save(note/(key+'.checked.json'),report)
    print('VERIFIED',key,report['inputs'],report['usable'],seconds,report.get('issues'))
    must(not report.get('issues'),'new quality signal')
    print('PASS COMPLETE',name+'_'+str(index),stamp(),flush=True)

def assemble(name,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    verify_assignment(p,s)
    earlier=e/'核验'/(s['recovery_source']+'.json');old=read(earlier)
    failed=old['interruption'];prefix=failed['active_before_exit']
    rows=old['intact'].copy();tail0=None
    for i in range(3,6):
        a=s['assignments'][i]
        z=inspect_tail(p,s)if i==3 else closed_group(p,s,i)
        must(z==read(e/'work'/(name+'-receipts')/(a['key']+'.checked.json')),'independent check')
        if i==3:tail0=z
        else:rows.append(z)
    must([k['variant']for k in rows]==['independent','group','immediate','group','independent']and not any(r['issues']for r in rows),'kept groups')
    n=sum(len(r['parts'])for r in rows)+len(tail0['parts'])+1
    must(n==36,'one exposure per scheduled client')
    total=Counter(assigned=n,complete_groups=len(rows),intact_clients=n-6,interrupted_clients=1,resumed_clients=5,
              valid_controls=sum(v['inputs'] for v in rows),valid_usable=sum(v['usable']for v in rows),
              split_controls=prefix['inputs']+tail0['inputs'],split_usable=prefix['eligible']+tail0['usable'])
    from rolling_review import aggregate
    pairs=aggregate(rows[:3],'auto');consistent=aggregate([v for v in rows if v['variant']!='immediate'],'auto')
    save(e/'核验'/(slug(out)+'.json'),dict(plan=sha(p),initial=sha(earlier),program=s['program'],code=sha(Path(__file__)),
          totals=total,records=rows,complete_first=pairs,both_rounds=consistent,interruption=failed,tail=tail0,
          scope='All 36 original assignments accounted for, one incomplete by technical stop. No combined wall rate for the split group. Compare all three settings in the first order only, and two supported arms in both orders. No replacement of the measured prefix.'))
    print('RECONCILED',dict(total),consistent['independent']['vs_group'])
if __name__=='__main__':
    if sys.argv[1]=='tail':tail(sys.argv[2])
    elif sys.argv[1]=='run':run_remainder(sys.argv[2],int(sys.argv[3]))
    else:assemble(*sys.argv[1:3])
