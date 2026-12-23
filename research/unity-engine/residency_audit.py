"""Validate every warm restart and report scene exposure separately from nominal inputs."""
from __future__ import annotations
from engine_run import *
from time_review import Trace,table
from service_review import service
from transition_review import intervals
from verify_queries import typed,pooled
from delivery_audit import account
from load_review import heap
import gzip
import numpy as np
def sample_session(d,diagnose=False):
    m=read(d/'manifest.json');v=m['options'];reports=[]
    s,episodes=service(d)
    must(s['slots']==1 and s['controlled_inputs']==s['callback_count'],'slot response')
    home=d/'slot01';first=None;statuses=Counter();overlap=Counter();events=Counter()
    for j,epoch in enumerate(episodes):
        t=Trace(home,j);start=read(t.folder/'entry.json')
        log=t.recording/'states.jsonl.gz'
        proof=account(home/('meter-%03d.f64'%j))
        must(proof['n']==t.num,'input extent')
        if not proof['complete']:
            overlap.update({'delivery_'+k:v for k,v in proof['errors'].items()})
            must(diagnose and bool(proof['errors']) and set(proof['errors'])<={'pressed','released'},'input coverage')
        must(not t.facts()['checks']['proposed_diff'],'closed loop')
        user=table(home/('time-%03d.tsv'%j));clock=table(home/('domain-%03d.tsv'%j))
        must(user['frames']==t.num and user['domain']==v['extra']['LAB_CLOCK'],'timing domain')
        if user['domain']=='simulation':must(clock['managed']==83,'active sites')
        step=home/('transitions-%03d.tsv'%j)
        delay=intervals(step,t)if step.exists()else None
        meter=typed(home,j)or pooled(home,j)
        must(meter is not None,'guarded query not present')
        seen=0;prior=None;locations=[];time0=None;after=[];damage=0;hp_low=None;boss=None;story=[];head=None
        with gzip.open(log,'rt',encoding='utf-8-sig')as stream:
            for line in stream:
                state=json.loads(line)
                at=state['frame'];must(0<=at<t.num and (prior is None or at>prior),'state order')
                prior=at;seen+=1
                loc=[state['chapter'],state['room'],state['map']]
                if loc[2]and 'Chapter'in loc[0]:
                    if time0 is None:time0=at;head=state['skull']
                    if not locations or locations[-1][1:]!=loc:locations.append([at,*loc])
                    if not story or story[-1]!=loc[0]:story.append(loc[0])
                if state['bossKills'] and boss is None:boss=at
        markers=t.latest
        label=epoch['terminal'];statuses[label]+=1
        for chapter in story:events[chapter]+=1
        if meter['total']['faults']:overlap['query_mismatches']+=meter['total']['faults']
        if meter['total']['nativeAfter']:overlap['native_after']+=meter['total']['nativeAfter']
        if time0 is not None:
            time_to=(t('endstamp')[max(0,time0-1)]-t('stamp')[0])/t.frequency
        else:time_to=None
        usage=heap(home,j)
        reached=dict(index=j,profile=user['domain'],delivery=proof,inputs=t.num,run_seconds=t.end['wall'],active=t.end['rate'],
                    first_live_map=time0,entry_seconds=float(time_to)if time_to is not None else None,entry_skull=head,
                    play_seconds=float(t('delta').sum()),observed_scenes=locations,chapters=story,
                    boss_first=boss,pause_inputs=int(np.sum(t('speed')==0)),visible_enemy_inputs=int(np.sum(t('enemy')>0)),
                    query=meter['total'],phase=delay and delay['phase_ticks'],dedicated_delay=delay and delay['delay_s'],
                    ending=label,reset_seconds=t.end['reset'],gc=epoch['gc'],process_end=t.end['end_memory']['private'],
                    memory=usage,clock=clock,logs=seen,
                    final={k:markers.get(k)for k in ('room','map','chapter','hp','damage','taken','kills','bossKills','why','stop','skull','outcome','gold')})
        reports.append(reached)
    return s,dict(records=reports,exposures=events,terminal_status=statuses,issues=overlap)
def report(label,tests,diagnose=False):
    root=envroot('SKUL_EVIDENCE')
    record={};services=[]
    for name in tests:
        s,q=sample_session(root/'实验'/slug(name),diagnose);record[name]=q;services.append(s)
        print(name,s['controlled_inputs'],round(s['effective_active_hz'],2),round(s['logic_speed'],2),
              dict(q['terminal_status']),dict(q['issues']),[r['final']['room']for r in q['records']],[round(v,1)for v in s['resources']['peak_private'].values()])
    out=root/'核验'/slug(label);out.mkdir()
    strict=not any(r['issues']for r in record.values())
    save(out/'exposure.json',dict(panels=record,script=sha(Path(__file__)),strict_delivery_and_queries=strict,
         diagnostic_only=diagnose,formal_training_approved=False))
    save(out/'services.json',services)
    print('PASS audited sessions'if strict else 'INELIGIBLE diagnostic only',sum(r['controlled_inputs']for r in services))
    if not strict:raise SystemExit(2)
if __name__=='__main__':report(sys.argv[1],[k for k in sys.argv[2:]if k!='--diagnose'],'--diagnose'in sys.argv[2:])
