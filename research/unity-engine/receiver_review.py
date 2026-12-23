"""Post-hoc receiver check without relying on the order of damage draws.
Use this in addition to, never as a replacement for, the preregistered interval evidence.
"""
from engine_run import *
from contact_review import Trace,events,proof
import math,gzip
from collections import defaultdict,Counter

def engage(t):
    by=defaultdict(list);totals=Counter();rows=[];reasons=Counter()
    for event in events(t):
        if event['phase'] in ('contact','after'):by[int(event['tick'])].append(event)
    def hp(frame,obj):
        if obj in frame['enemyIds']:return frame['enemies'][13*frame['enemyIds'].index(obj)+4]
    with gzip.open(t.witness,'rt',encoding='utf-8-sig') as f:
        before=json.loads(next(f))
        for tick,line in enumerate(f):
            after=json.loads(line)
            must(before['frame']==tick and after['frame']==tick+1,'order')
            local=by.get(tick,())
            targets=defaultdict(list)
            direct=False
            for z in local:
                targets[z['receiver']].append(z)
                if z['actorClass']in ('Player','PlayerMinion'):direct=True
            for k,records in targets.items():
                selected=[v for v in records if v['phase']=='after'and v['actorClass']not in ('','Player','PlayerMinion')
                         and v['receiverClass']not in ('','Player','PlayerMinion')and float(v['value'])>0]
                totals['nonplayer_receipts']+=len(selected)
                if not selected:continue
                def exclude(reason):reasons[reason]+=len(selected)
                if [v['phase']for v in records]!=['contact','after']:
                    exclude('nonunique_contact');continue
                if any(records[0][k]!=records[1][k]for k in ['actorClass','actorKey','actorId','key','receiverClass','critical']):
                    exclude('unstable_identity');continue
                h0=hp(before,int(k));h1=hp(after,int(k));event=selected[0]
                if h0 is None or h1 is None:
                    exclude('missing_visible_target');continue
                if not math.isclose(h0-h1,float(event['value']),abs_tol=1.e-5):
                    exclude('other_health_change');continue
                player=sum(after[k]-before[k]for k in ['physicalDealt','magicDealt','otherDealt'])
                rows.append(dict(tick=tick,source=event['actorKey'],receiver=event['key'],decrease=h0-h1,critical=bool(int(event['critical'])),
                     player_also_active=direct,progress_delta=after['damage']-before['damage'],player_credit=player))
                totals['receiver_matches']+=1
            before=after
    totals['unpaired_last_tick']=len(by.get(t.num-1,()))
    independent=[r for r in rows if not r['player_also_active']]
    totals.update(nonplayer_only=len(independent),nonplayer_only_ticks=len({r['tick']for r in independent}),
       without_player_credit=sum(r['player_credit']==0 and r['progress_delta']==0 for r in independent),
       decrease_in_isolation=sum(r['decrease']for r in independent))
    must(sum(reasons.values())+totals['receiver_matches']==totals['nonplayer_receipts'],'counts')
    return dict(summary=totals,excluded=reasons,matched=rows)

def audit(protocol,label):
    e=envroot('SKUL_EVIDENCE');plan=e/'work'/(slug(protocol)+'.json')
    groups={};summary=Counter()
    for cmd in read(plan)['jobs']:
        t=Trace(e/'实验'/slug(cmd[0])/'slot01')
        must(proof(t.slot)['complete'],'callback')
        x=engage(t);groups[cmd[0]]=x;summary.update(x['summary'])
        print(cmd[0],dict(x['summary']),dict(x['excluded']))
    save(e/'核验'/(slug(label)+'.json'),dict(rows=groups,all=summary,study=sha(plan),script=sha(Path(__file__)),
         restrictions='Receiver-level, both health values observed. Credit is a tick-level quantity, never sum credits across targets. Excludes last input without a new complete state and reports remaining callbacks.'))
    print('PASS receiver observation',dict(summary))
if __name__=='__main__':audit(*sys.argv[1:3])
