"""Differentiate a clean experiment exit from a successful or admissible sample."""
from __future__ import annotations
from engine_run import *
from collections import Counter
import csv
def audit(cut,label):
    e=envroot('SKUL_EVIDENCE');folder=e/'成本'/slug(cut)
    doc=read(folder/'summary.json')
    must(doc['table']==sha(folder/'attempts.csv'),'cost digest')
    totals=Counter();incidents=[];all_cases=Counter()
    with (folder/'attempts.csv').open(encoding='utf-8-sig')as f:
        for row in csv.DictReader(f):
            key=row['tag'];p=e/'实验'/slug(key)
            safe=read(p/'safety.json');must(sha(p/'safety.json')==row['safety'],'receipt')
            closed=ready=active=0;manual=[];force=0
            declined={read(v)['slot']for v in p.glob('denied-*.json')}
            no_process=[]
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
                elif not ended:manual.append(dict(seat=seat.name,exit=v))
            launched=safe['admissions']
            protected=all(safe[k]for k in ('no_clients','save_unchanged','original_binaries_unchanged'))
            complete=protected and launched==closed==active and not manual
            totals['admissions']+=launched;totals['clean_exits']+=closed
            totals['ready']+=ready;totals['forcibly_ended']+=force
            totals['declined_without_process']+=len(no_process)
            totals['preflight_refusals']+=int(row['status']=='denied')
            totals['unconfirmed_exit']+=int(not complete)
            totals['save_or_binary_alerts']+=int(not protected)
            totals['pressure_or_supervisor_alarms']+=int(bool(safe['faults']))
            peaks=0;last=None;early=Counter();monitor=0
            with (p/'resources.jsonl').open('rb')as records:
                for r in records:
                    v=json.loads(r);monitor+=1
                    if last is not None:peaks=max(peaks,v.get('sample_interval',v['at']-last))
                    last=v['at'];early.update(v.get('early',[]))
            must(monitor==safe['samples'],'lost telemetry')
            totals['samples']+=monitor;totals['gaps_over_two_seconds']+=int(peaks>2.)
            if row['status']in ('incomplete','quarantine','denied') or safe['faults']or peaks>2. or not complete:
                incidents.append(dict(label=key,status=row['status'],admitted=launched,ready=ready,exited=closed,protected=protected,clean=complete,
                        maximum_sample_interval=peaks,guard=safe['faults'],early=early,details=manual,refused_without_process=no_process,safety=sha(p/'safety.json')))
            all_cases[row['status']]+=1
    must(totals['admissions']==doc['admitted']and totals['clean_exits']==doc['clean_exits']and all_cases==doc['counter'],'cut reconciliation')
    save(e/'核验'/(slug(label)+'.json'),dict(utc=stamp(),cut=cut,source=sha(folder/'summary.json'),program=sha(Path(__file__)),
          precursor_flags=doc['unsafe'],totals=totals,classification=all_cases,exceptions=incidents))
    print('PASS counters',dict(totals))
    print('Review required',[(r['label'],r['status'],r['clean'])for r in incidents])
if __name__=='__main__':audit(*sys.argv[1:3])
