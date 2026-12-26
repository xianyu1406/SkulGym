"""Corroborate normal ending observations after a closed, finite performance test.
No control of the client, ranking, selection, retry, input sharing or win-rate evaluation.
"""
from engine_run import *
from service_review import service
from split_review import delivery
from decision_pass import prepare
from time_review import Trace
from session_health import lane

def classify(start,end):
    normal=start.get('difficulty')==end.get('difficulty')==-1
    fresh=(normal and start.get('normalFlag')is False and start.get('frame')==0 and
          start.get('chapter')=='Castle'and not start.get('outcome')and not start.get('resultSource')and
          start.get('rookie')is False and end.get('rookie')is False)
    observed=end.get('resultSource')=='UI.GameResult.ShowEndingResult'
    credit=end.get('normalFlag')is True
    win=end.get('outcome')=='victory'
    preconditions=(fresh and end.get('chapter')=='Chapter5'and end.get('stop')is False and end.get('bossKills',0)>0
                   and end.get('playSeconds',0)>start.get('playSeconds',0))
    if observed and credit and win and preconditions:return 'observed ending'
    if win or observed or credit:return 'needs review'
    return 'not observed'
def single(e,name):
    d=e/'实验'/slug(name);h=d/'slot01';p=h/'e000';t=Trace(h)
    a=read(p/'entry.json');b=t.latest
    must(t.spec['options']['mode']=='auto' and t.spec['case']['type']=='castle'and not t.spec['case']['practice']and
       t.spec['case']['request']['skipStory']is False and a['traits']==b['traits']==t.spec['case']['request']['traits'],'declared actor')
    accepted=classify(a,b);q,_=service(d);clock=t.facts();u=prepare(h);obs=delivery(t)
    issues=dict(delivery=sum(v for k,v in obs.items()if not k.startswith('raw_')),proposal=clock['checks']['proposed_diff'],
       alignment=sum(u['alignment'].values())+sum(u['issues'].values()),last=int(not u['terminal_connected']),
       callbacks=int(not q['callback_count']==t.num==q['controlled_inputs']),pressure=q['resources']['pressure'],query=q['sentinels']['query_faults'],
       corroboration=int(accepted=='needs review'or (accepted=='observed ending')!=(t.end['terminal']=='victory')))
    safety=read(d/'safety.json');exit=read(h/'exit.json')
    must(safety['no_clients']and safety['save_unchanged']and safety['original_binaries_unchanged']and not safety['faults']
        and exit['exited']and not exit['forced']and exit['removed']and exit['profile_same'],'operating protection')
    ticks=b['playSeconds']-a['playSeconds'];z=q['wall_active']
    details=lane(h,1,False);fields=('normalFlag','resultSource','outcome','stop','frame','room','chapter','map','playSeconds','bossKills','kills',
         'hp','maxHp','taken','damage','skull','nextSkull','traits','rookie','difficulty')
    return dict(label=name,terminal=t.end['terminal'],ending=accepted,issues=issues,
        confirmed=bool(accepted=='observed ending'and not any(issues.values())),exceptions=details['types'],frames=t.num,
        callbacks=q['callback_count'],fixed=q['fixed_steps'],elapsed_active=z,elapsed_inclusive=q['wall_inclusive'],
        game_timer=ticks,game_timer_rate=ticks/z,game_timer_rate_inclusive=ticks/q['wall_inclusive'],scaled_time=float(t('delta').sum()),
        speed=q['logic_speed'],start={k:a[k]for k in fields},last={k:b[k]for k in fields},
        actions=u['control_path'],ledger=u['ledger'],origin=sha(p/'entry.json'),result=sha(p/'latest.json'),receipt=sha(d/'safety.json'),
        raw_edges={k:v for k,v in obs.items()if k.startswith('raw_')},history_probe=u['meter'])
def examine(key,name):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');s=read(p)
    records=[]
    for row in s['jobs']:
        d=e/'实验'/slug(row[0]);ack=read(e/'work'/(key+'-receipts')/(row[0]+'.json'))
        must(ack['exit']==0 and all(sha(d/k)==v for k,v in ack['hashes'].items()),'original receipts')
        z=single(e,row[0]);records.append(z)
        print(z['label'],z['terminal'],z['confirmed'],z['frames'],z['game_timer'],round(z['elapsed_active'],2),round(z['elapsed_inclusive'],2),z['issues'])
    save(e/'核验'/(slug(name)+'.json'),dict(assignment=sha(p),program=sha(Path(__file__)),trials=records,
       scope='Post hoc normal-mode terminal corroboration at one repeated synthetic castle condition. Result UI and the normal progression bit are two fields in the same engine. Exceptions are retained. No player save persistence, hidden boss, win-rate or generalization claim.'))
if __name__=='__main__':examine(*sys.argv[1:3])
