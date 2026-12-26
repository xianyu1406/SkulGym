"""Audit a controlled prefix and a denied cold path without imputing missing jobs."""
from engine_run import *
from rolling_lab import versions,physical,active_limits,WAVES,LANES
from rolling_review import verify
from intake_alignment import verify as paired
from time_review import Trace,table
from contact_review import proof
from split_review import delivery
from scaling_witness import describe
from width_trials import equal
from session_health import lane
from confirmation_review import price
from fidelity import tapetest
from capacity import needed_disk

def classify(h):
    v=read(h/'exit.json')
    must(v['exited']and v['removed']and v['profile_same']and not v['forced'],'exit and isolation')
    if v['code']is None:
        must(not any((h/n).exists()for n in ('player.log','admission.json','ready.json','sample-000','e000'))and
             not list(h.glob('meter-*.f64')),'no client or control')
        return 'not_admitted'
    must(v['code']==0 and not v['error']and (h/'e000/result.json').exists(),'not a complete controlled client')
    return 'complete'
def report(tag,out):
    e=envroot('SKUL_EVIDENCE')
    p=e/'work'/(slug(tag)+'.json');s=read(p)
    must(s['methods']==versions()and s['phase']=='fixed','unchanged diagnostic')
    args=s['assignments'];work=p.parent/(tag+'-receipts')
    prior=[]
    for i,c in enumerate(args[:-1]):
        z=verify(p,s,i)
        must(z==read(work/(c['key']+'.checked.json'))and not z['issues'],'completed group')
        prior.append(z)
    last=args[-1];key=last['key'];entry=read(work/(key+'.json'))
    h=e/'实验'/key;safe=read(h/'safety.json')
    must(entry['source']==sha(p)and entry['exit']and sha(h/'resources.jsonl')==safe['resources']and
        all(sha(h/k)==v for k,v in entry['evidence'].items())and
        safe['admissions']==4 and all(safe[k]for k in ('no_clients','save_unchanged','original_binaries_unchanged'))and
        not(h/'timing.json').exists(),'partial close')
    points=list(h.glob('denied-*.json'));must(len(points)==1,'primary denial')
    f=points[0];obs=read(f);evidence=obs['evidence']
    must(evidence['status']=='denied'and len(evidence['attempts'])==1 and set(obs['why'])=={'busy','cpu_busy'},'CPU condition')
    x=evidence['attempts'][0]
    timeline=dict(before=obs['sample']['cpu'],after=x['sample']['cpu'],recorded_elapsed_ms=(x['sample']['at']-obs['sample']['at'])*1000,
            bracket_us=x['seconds']*1e6,first=obs['slot'],timer=sha(f))
    prefix=e/'实验/steady_fixed26_00_w1/slot01'
    must(sha(prefix/'meter-000.f64')==s['earlier'],'original reference')
    reference=describe(Trace(prefix));window=[]
    raw=[json.loads(z)for z in (h/'resources.jsonl').read_bytes().splitlines()]
    must(not any(z['pressure']or z.get('early')for z in raw),'sustained pressure')
    settings=read(h/'preflight.json')
    def margin(sensor,active):
        return active_limits(sensor,active,Guard(),settings['facts']['page_total'],512,e.drive[0],needed_disk(6000,960,1,1)*WAVES)
    for j in range(1,LANES*WAVES+1):
        slot=h/('slot%02d'%j)
        kind=classify(slot);result=dict(slot=j,status=kind,closed=sha(slot/'exit.json'))
        if kind=='complete':
            t=Trace(slot);g=t.facts()['checks'];a=read(slot/'admission.json')
            must(t.num==6000 and a['dll']==s['program']and not any(g[k]for k in
                 ('gaps','unread','bind_errors','held_errors','sensor_errors','game_time_errors')),'coverage')
            must(paired(a['paired'],Guard(),margin)and a['physical_lane']==physical(j),'aligned measurement')
            must(not any(v for k,v in delivery(t).items() if not k.startswith('raw_'))and not price(t)['appraisal']['invalid']and
                proof(slot,0)['complete']and table(slot/'callbacks-000.tsv')['callbacks']==t.num and
                table(slot/'query-outcome-000.tsv')['faults']==0,'action and sample quality')
            tapetest(t,e/'实验/tree01/slot01/actions.bin')
            must(equal(reference,describe(t))['aligned'],'projection')
            result.update(inputs=t.num,steps=g['fixed_steps'],meter=sha(slot/'meter-000.f64'),admission=sha(slot/'admission.json'),
                     native_errors=lane(slot,1,False)['types'])
        else:result.update(reason=read(slot/'failure.json')['kind'],failure=sha(slot/'failure.json'))
        window.append(result)
    totals=dict(prior_clients=sum(len(a['parts'])for a in prior),prior_inputs=sum(a['inputs']for a in prior),
               tail_clients=sum(r['status']=='complete'for r in window),tail_inputs=sum(r.get('inputs',0)for r in window),
               not_admitted=sum(r['status']=='not_admitted'for r in window),held_seconds=entry['seconds'])
    must(totals['tail_clients']==4 and totals['not_admitted']==2,'coverage')
    save(e/'核验'/(slug(out)+'.json'),dict(plan=sha(p),method=sha(Path(__file__)),totals=totals,aligned_prefix=window,
          first_groups=prior,safety=sha(h/'safety.json'),trigger=timeline,
          scope='No substitution. Only five closed cohorts and four complete clients from the sixth cohort. No full-cohort speed inference or permission to use this incomplete block. Milliseconds are between reading labels, not the CPU averaging period.'))
    print('ACCOUNTED',totals,timeline)
if __name__=='__main__':report(*sys.argv[1:3])
