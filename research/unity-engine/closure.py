"""Differentiate a clean experiment exit from a successful or admissible sample."""
from __future__ import annotations
from engine_run import *
from collections import Counter
import csv
def peer_aborted(seat,v,declined,faults):
    # A sibling can be denied while this path waits for the startup lock.
    # Never infer absence from a missing READY report alone.
    if (not declined or v['code']is not None or not v['exited']or not v['removed']or v['forced']or
        v['error']or not v['profile_same']or not seat.name[4:].isdigit()or int(seat.name[4:])in declined):return False
    names={x.name for x in seat.iterdir()}
    if not {'failure.json','exit.json'}<=names or names-{'failure.json','start.json','exit.json'}:return False
    reason=read(seat/'failure.json')
    return bool(reason['kind']=='RuntimeError'and reason['message'].startswith('lab stopped ')and
        any(row['why']=='slot '+str(k)+' RuntimeError' for k in declined for row in faults))
def audit(cut,label):
    e=envroot('SKUL_EVIDENCE');folder=e/'成本'/slug(cut)
    doc=read(folder/'summary.json')
    must(doc['table']==sha(folder/'attempts.csv'),'cost digest')
    totals=Counter();incidents=[];all_cases=Counter();simultaneous=Counter();periods=Counter();mapping=Counter()
    with (folder/'attempts.csv').open(encoding='utf-8-sig')as f:
        for row in csv.DictReader(f):
            key=row['tag'];p=e/'实验'/slug(key)
            safe=read(p/'safety.json');must(sha(p/'safety.json')==row['safety'],'receipt')
            closed=ready=active=0;manual=[];force=0
            declined={read(v)['slot']for v in p.glob('denied-*.json')}
            no_process=[];peer_cancelled=[]
            for seat in p.glob('slot*'):
                ready+=int((seat/'ready.json').exists())
                if not(seat/'exit.json').is_file():continue
                v=read(seat/'exit.json')
                force+=int(v['forced'])
                ended=v['code']==0 and not v['error']and v['profile_same']and v['removed']and v['exited']and not v['forced']
                closed+=int(ended)
                if v['code']is not None:active+=1
                # On a denied second admission the first process waits at a barrier.
                # Its companion has only a controller exit receipt and no OS child.
                denied=(v['code']is None and seat.name[4:].isdigit()and int(seat.name[4:])in declined and
                        v['exited']and v['removed']and not v['forced']and not v['error']and v['profile_same']and
                        not any((seat/k).exists() for k in ('admission.json','player.log','ready.json'))and
                        not any(seat.glob('meter-*.f64')))
                if denied:no_process.append(seat.name)
                elif not ended:
                    if peer_aborted(seat,v,declined,safe['faults']):peer_cancelled.append(seat.name)
                    else:manual.append(dict(seat=seat.name,exit=v))
            launched=safe['admissions']
            protected=all(safe[k]for k in ('no_clients','save_unchanged','original_binaries_unchanged'))
            complete=protected and launched==closed==active and not manual
            totals['admissions']+=launched;totals['clean_exits']+=closed
            totals['ready']+=ready;totals['forcibly_ended']+=force
            totals['declined_without_process']+=len(no_process)
            totals['cancelled_after_other_refusal']+=len(peer_cancelled)
            totals['preflight_refusals']+=int(row['status']=='denied')
            totals['unconfirmed_exit']+=int(not complete)
            totals['save_or_binary_alerts']+=int(not protected)
            totals['pressure_or_supervisor_alarms']+=int(bool(safe['faults']))
            must(safe['resources']==sha(p/'resources.jsonl'),'resource ledger drift')
            peaks=0;last=None;early=Counter();monitor=0;live_max=0
            with (p/'resources.jsonl').open('rb')as records:
                for r in records:
                    v=json.loads(r);monitor+=1
                    live=len(v['processes']);live_max=max(live_max,live);periods[live]+=1
                    if last is not None:peaks=max(peaks,v.get('sample_interval',v['at']-last))
                    last=v['at'];early.update(v.get('early',[]))
            must(monitor==safe['samples']and live_max<=launched,'lost telemetry or unregistered client')
            totals['samples']+=monitor
            totals['largest_observed_cohort']=max(live_max,totals['largest_observed_cohort'])
            simultaneous[live_max if monitor else 'missing']+=1
            mapping[str(launched)+'/'+(str(live_max)if monitor else 'unmeasured')]+=1
            totals['gaps_over_two_seconds']+=int(peaks>2.)
            if row['status']in ('incomplete','quarantine','denied') or safe['faults']or peaks>2. or not complete:
                incidents.append(dict(label=key,status=row['status'],admitted=launched,ready=ready,exited=closed,protected=protected,clean=complete,
                        maximum_sample_interval=peaks,guard=safe['faults'],early=early,details=manual,refused_without_process=no_process,peer_cancelled_without_process=peer_cancelled,safety=sha(p/'safety.json')))
            all_cases[row['status']]+=1
    must(totals['admissions']==doc['admitted']and totals['clean_exits']==doc['clean_exits']and all_cases==doc['counter'],'cut reconciliation')
    save(e/'核验'/(slug(label)+'.json'),dict(utc=stamp(),cut=cut,source=sha(folder/'summary.json'),program=sha(Path(__file__)),
          precursor_flags=doc['unsafe'],totals=totals,classification=all_cases,exceptions=incidents,
          sampled_peak={str(k):v for k,v in simultaneous.items()},observed_processes={str(k):v for k,v in periods.items()},
          admissions_vs_peak=mapping,scope='Lifecycle admissions are counted across cold restarts. Peak concurrent clients are a lower bound from process sampling.'))
    print('PASS counters',dict(totals))
    print('Review required',[(r['label'],r['status'],r['clean'])for r in incidents])
if __name__=='__main__':audit(*sys.argv[1:3])
