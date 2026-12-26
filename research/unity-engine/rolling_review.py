"""Reconstruct the cold queue from slot and controller evidence, including idle gaps."""
from engine_run import *
from rolling_lab import physical,LANES,WAVES,dispatch,versions,options_for,clear_identity
from cohort_contract import Segment,combine
from time_review import Trace,result,table
from scaling_witness import describe
from width_trials import equal
from decision_pass import prepare
from split_review import delivery
from confirmation_review import price
from contact_review import proof
from session_health import lane
from fidelity import tapetest
from collections import defaultdict
from statistics import geometric_mean
import numpy as np

def verify(p,s,i):
    e=envroot('SKUL_EVIDENCE')
    cmd=s['assignments'][i];opt=options_for(cmd,s,e)
    work=p.parent/(p.stem+'-receipts')
    receipt=work/(opt.label+'.json');rec=read(receipt);root=e/'实验'/opt.label
    must(rec['exit']==0 and rec['source']==sha(p)and len(rec['evidence'])==4 and
         all(sha(root/k)==v for k,v in rec['evidence'].items()),'receipt')
    packet=result(root);safe=read(root/'safety.json');m=read(root/'manifest.json');r=read(root/'timing.json')
    intake=work/(opt.label+'.intake.json')
    must(sha(intake)==m['intake']and read(intake)['sample']['qualified']and sha(p)==m['study']and
        m['queue']==s['methods']['rolling_lab.py']and m['driver']==s['methods']['engine_run.py']and
        m['variant']==cmd['variant']==dispatch(s['phase'])[i]and
        sha(e/'基准/design02.json')==s['inventory']and m['case']==read(e/'基准/design02.json')['cases'][opt.case],'conditions')
    cfg=vars(opt).copy()
    if opt.tape:cfg['tape']=dict(bytes=Path(opt.tape).stat().st_size,sha=s['input'])
    must(m['options']==cfg and
        safe['admissions']==len(r['records'])==LANES*WAVES and r['width']==LANES and r['rounds']==WAVES,'width')
    rows=[json.loads(x)for x in (root/'resources.jsonl').read_bytes().splitlines()]
    peak=max(len(x['processes'])for x in rows)
    must(all(clear_identity(list(map(int,x['processes'])))for x in rows)and peak<=LANES,'physical overlaps')
    seen={int(k)for x in rows for k in x['processes']}
    must(seen==set(range(1,LANES*WAVES+1)),'partial supervision')
    warnings=sum(bool(x.get('early')or x['pressure'])for x in rows)
    reference=None
    if opt.mode=='full':
        z=e/'实验/steady_fixed26_00_w1/slot01'
        must(s['earlier']==sha(z/'meter-000.f64')and sha(Path(opt.tape))==s['input'],'single-client reference')
        reference=describe(Trace(z))
    records=[];items=[];clock=[];outcomes=Counter();exceptions=Counter();issues=Counter();private=0
    if warnings:issues['resource']+=warnings
    active_cpu=0.;starts=[];observed=0.;physics=0;callbacks=0
    for j,q in enumerate(r['records'],1):
        h=root/('slot%02d'%j);t=Trace(h);end=t.end;z=t.facts();test=z['checks']
        a=read(h/'admission.json');ready=read(h/'ready.json')
        must(q['slot']==j and q['records']==[end]and a['dll']==s['program']and a['physical_lane']==physical(j)
            and not a['full_reserve']['reasons']and t.num==end['frames']and ready['isolated'],'logical and physical identity')
        from intake_alignment import verify as verify_alignment
        from rolling_lab import active_limits
        from capacity import needed_disk
        guard=Guard();page=read(root/'preflight.json')['facts']['page_total']
        extra=512 if opt.mode=='full'else 1408
        def verify_margin(sample,held):return active_limits(sample,held,guard,page,extra,e.drive[:1],needed_disk(opt.frames,960,1,1)*WAVES)
        must(verify_margin(a['sample'],a['peers'])==a['paired']['legacy']and verify_alignment(a['paired'],guard,verify_margin),'paired intake')
        if j>LANES:
            intake0=read(root/('next-%02d.json'%j))
            must(intake0['ticket']==j and intake0['accepted']and len(intake0['windows'])>=2 and
                all(x['ok']and len(x['rows'])==8 and not any(r['bounds']['reasons']for r in x['rows'])for x in intake0['windows'][-2:]),'re-admission')
        if any(test[k]for k in ('gaps','unread','bind_errors','held_errors','sensor_errors','game_time_errors')):issues['chronology']+=1
        keys=delivery(t)
        if any(v for k,v in keys.items()if not k.startswith('raw_')):issues['delivery']+=1
        notes=lane(h,1,False);exceptions.update(notes['types'])
        if notes['metrics']['type_fault']or notes['metrics']['stalled']or(opt.mode=='auto'and not notes['attributed']):issues['progress']+=1
        status=table(h/'query-outcome-000.tsv')
        if not status or status['faults']:issues['query']+=1
        cb=table(h/'callbacks-000.tsv')
        if not proof(h,0)['complete']or cb['callbacks']!=t.num:issues['callbacks']+=1
        f=read(t.folder/'evidence.json')['files']
        must(all(sha(t.recording/k)==v for k,v in f.items()),'episode integrity')
        check=price(t)
        if check['appraisal']['invalid']:issues['price']+=1
        live=0;fixed=None;ledger=None
        if opt.mode=='full':
            tapetest(t,Path(opt.tape));fixed=equal(reference,describe(t))
            if not fixed['aligned']or t.num!=opt.frames:issues['state']+=1
        else:
            witness=prepare(h);live=witness['live']['fighting']['n'];ledger=witness['ledger']
            if any(witness['issues'].values())or any(witness['alignment'].values())or not witness['terminal_connected']or test['proposed_diff']:issues['actions']+=1
        if t.num!=opt.frames and end['terminal']=='budget':issues['extent']+=1
        tapetest(t,t.recording/'actions.bin')
        records.append(Segment(physical(j),end['monotone_begin'],end['monotone_end'],t.num,live,end['terminal']))
        clock.append(np.diff(t('stamp'))*1e6/t.frequency)
        outcomes[end['terminal']]+=1
        active_cpu+=z['cpu'];observed+=z['timing']['ingame_s'];physics+=test['fixed_steps'];callbacks+=cb['callbacks']
        private=max(private,max(k['peak_private']for x in rows for n,k in x['processes'].items()if int(n)==j))
        starts.append(ready['startup'])
        items.append(dict(ticket=j,lane=physical(j),time=dataclasses.asdict(records[-1]),fixed=fixed,readback=keys,
            sampling_steps=len(a['paired']['attempts']),initial_reserve_hold=bool(a['paired']['legacy']['reasons']),
            maximum_skew=max(z['seconds']for z in a['paired']['attempts']),
            chapter=t.latest['chapter'],room=t.latest['room'],started=ready['startup'],reset=z['reset'],quit=t.exit['quit'],
            log=notes['version'],meter=sha(h/'meter-000.f64'),ledger=ledger,query=status,receipt=sha(h/'admission.json')))
    summary=combine(records,expected_width=LANES,inclusive=safe['elapsed'],dispatch=rec['seconds'])
    must(summary['controls']==r['frames']==callbacks and math.isclose(summary['active'],r['interval'])and math.isclose(summary['control_hz'],r['rate']),'wall span')
    active=summary['active'];duration=rec['seconds'];n=summary['controls'];tokens=summary['usable']
    resource=packet['resource']
    latencies=np.concatenate(clock)
    return dict(tag=opt.label,variant=cmd['variant'],wall=duration,active=active,inputs=n,usable=tokens,usable_hz=tokens/duration,
        controlled_hz=n/duration,callback=callbacks,physics=physics,outcomes=outcomes,observed_live=peak,parts=items,
        issues=dict(issues),events=dict(exceptions),resource=resource,peak_private=private,summary=summary,game_seconds=observed,
        start_median=statistics.median(starts),cpu_10k=active_cpu*10000/n,cpu_total_10k=resource['CPU_observed']*10000/n,
        p95=float(np.percentile(latencies,95)),p99=float(np.percentile(latencies,99)),hashes=dict(start=sha(intake),end=sha(receipt)))
def aggregate(rows,phase):
    results={};by_variant=defaultdict(list)
    for z in rows:by_variant[z['variant']].append(z)
    for k,items in by_variant.items():
        u=results[k]=dict(groups=len(items),admitted=sum(len(x['parts'])for x in items),controls=sum(x['inputs']for x in items),
              usable=sum(x['usable']for x in items),deaths=sum(x['outcomes'].get('death',0)for x in items),
              max_private=max(x['resource']['sum_private_peak_observed']for x in items),min_commit=min(x['resource']['minimum']['available']for x in items),
              events=sum(sum(x['events'].values())for x in items),wall=sum(x['wall']for x in items))
        for j in ('usable_hz','controlled_hz','cpu_10k','cpu_total_10k','p95','p99'):
            u[j]=geometric_mean(x[j]for x in items)if min(x[j]for x in items)>0 else 0.
        for j,term in enumerate(('neither','single','both')):
            u[term]=sum(x['summary']['occupancy'][j]for x in items)
    field='controlled_hz'if phase=='fixed'else'usable_hz'
    for k,u in results.items():
        for other in ('group','immediate'):
            if other not in results or not results[other][field]or len(by_variant[k])!=len(by_variant[other]):continue
            pairs=[x[field]/v[field]for x,v in zip(by_variant[k],by_variant[other])]
            u['vs_'+other]=dict(measured=pairs,ratio=u[field]/results[other][field])
    return results
def analyze(name,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p);acc=[]
    must(s['methods']==versions(),'analysis drift')
    for i,a in enumerate(s['assignments']):
        q=verify(p,s,i)
        must(q==read(e/'work'/(name+'-receipts')/(a['key']+'.checked.json')),'recomputation')
        acc.append(q)
    result=aggregate(acc,s['phase'])
    outcome=dict(methods=versions(),program=s['program'],phase=s['phase'],design=sha(p),qualified=all(not r['issues']for r in acc),
         records=acc,by_variant=result,
         scope='Two physical lanes, three cold rounds per lane, no process reuse. Highest-level timings include entry sampling, launch, handoff, closure and record hashes, not independent offline checks. Two repeats per configuration are descriptive, not independent starts.')
    save(e/'核验'/(slug(out)+'.json'),outcome)
    print('QUEUE',s['phase'],outcome['qualified'],sum(x['inputs']for x in acc))
    for k,z in result.items():print(k,z)
if __name__=='__main__':analyze(*sys.argv[1:3])
