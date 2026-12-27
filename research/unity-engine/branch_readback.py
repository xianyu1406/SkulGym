"""Read a real persisted checkpoint and assess cold continuations, without writing saves."""
from __future__ import annotations
import argparse,json,hashlib,os,math
from pathlib import Path
from exception_trace import entry,read,digest,require

def project_save(t):
    names={'health':'hp','first':'skull','second':'nextSkull','gold':'gold','bones':'bones',
           'mirrorWins':'wins','witch':'traits','selectedMirror':'difficulty','pathIndex':'path','stageIndex':'stage'}
    return {new:t[old]for old,new in names.items()}

def compare_start(t,game):
    target=project_save(t)
    return {k:dict(saved=v,observed=game.get(k)) for k,v in target.items()if game.get(k)!=v}

def identify(root,tag,folder):
    campaign=root/'原生轨迹27'/tag;start=campaign/'initial/observed.json'
    plan=folder/(tag+'.plan.json');receipt=folder/(tag+'.review.json');terminal=campaign/'report.json'
    rule=read(plan);inspection=read(receipt)
    require(digest(plan)==inspection["study"]and rule['rule']['source']==inspection['start']==digest(campaign/'opening.dat')
        and rule['rule']['cold']==digest(start)and inspection['report']==digest(terminal),'study binding')
    report=read(terminal);run=campaign/'play-0001';ep=read(run/'episode.json')
    controller=rule['rule']['program']
    require(inspection['game_status']==ep['status']==report['game_status']and report['runs'][0]['verified']
       and inspection['trials']==1 and inspection['clock']==ep['clock']and not inspection['disagreements'],'exposure')
    require(inspection['checkpoint']==digest(campaign/'latest.dat')==digest(run/'native-slot/checkpoint.dat')
      ==digest(campaign/'reopen-0001/native-slot/source.dat'),'saved bytes')
    require(all(all(read(q/'protection.json')[k]for k in ('intact','closed','removed','unchanged'))
                for q in campaign.iterdir() if q.is_dir()and (q/'logs').is_dir()),'protection')
    b=read(campaign/'reopen-0001/observed.json')
    require(inspection['cold']==digest(campaign/'reopen-0001/observed.json'),'readback')
    return dict(tag=tag,observed=read(start),cold=b,prepared=rule,ep=ep,first=read(run/'entry.json'),technical=inspection['technical'],
        cost=dict(cpu=sum(v['cpu']for v in inspection['hosts']),seconds=sum(v['elapsed']for v in inspection['hosts']),
                  private=max(v['peak']for v in inspection['hosts'])),
        identity=dict(program=controller,source=digest(campaign/'opening.dat'),plan=digest(plan),receipt=digest(receipt),result=digest(terminal),
                      cold=inspection['cold'],goal=inspection['goal'],actions=inspection['controls'],checkpoint=inspection['checkpoint']))
def checkpoint(root):
    tag='boundstage27';x=identify(root,tag,root/'章节交接采样27')
    game=x['ep']['end'];cold=x['cold'];directory=root/'原生轨迹27'/tag
    end=read(directory/'play-0001/boundary.json')
    require(end['frame']==game['frame'] and end['room']==game['room'] and end['chapter']==game['chapter']=='HardmodeChapter5','chapter')
    require(cold['continued']and cold['selectedMirror']==3 and x['ep']['status']=='paused','not a win')
    require(x['ep']['world']==cold,'warm to cold')
    start=compare_start(x['observed'],x['first'])
    return dict(tag=tag,identity=x['identity'],cost=x['cost'],boundary=end,initial_delta=start,
        save_delta=compare_start(cold,game),warm_matches_cold=True,entry=project_save(cold),
        controls=game['frame'],base_report=digest(directory/'play-0001/boundary.json'))

def analyze(root,order):
    base=checkpoint(root);origin=root/'原生轨迹27'/base['tag']
    prior=read(origin/'reopen-0001/observed.json')
    records=[];first_seed=None
    for tag,sensor in order:
        p=root/('原生日志观测27'if sensor else'独立交互玩家27')
        x=identify(root,tag,p);g=x['first'];r=x['identity'];c=x['cold']
        require(x['observed']==prior and r['source']==base['identity']['checkpoint'] and
                r['goal']==base['identity']['goal']and x['prepared']['input']==base['tag'] and
                x['prepared']['rule']['planned']=='resume','fresh entry')
        require(x['prepared']['ticks']==72000 and x['prepared']['runs']==1,'window')
        require(not (origin/'latest.dat').samefile(root/'原生轨迹27'/tag/'opening.dat'),'no alias')
        proof=entry(root,tag);labels=proof['extra']
        if first_seed is None:first_seed=g['seed']
        require(sensor==bool(labels),'observer presence')
        errors=proof['logs']['play-0001']['records']
        align=labels and labels['alignment'];observations=(labels or {}).get('readout',{})
        confident=bool(labels and align['identical']and observations['missed']==0)
        notifications=observations.get('events',[]) if confident else []
        event_count=sum(v['active']and v['kind']=='Exception'for v in notifications)
        status=dict(seed=g['seed'],chapter=g['chapter'],matches_seed=g['seed']==first_seed,initial_delta=compare_start(prior,g))
        records.append(dict(tag=tag,observer=sensor,entry=status,cost=x['cost'],identity=r,controls=proof['controls'],
             outcome=proof['result'],highest=c['highestMirror'],wins=c['mirrorWins'],technical=x['technical'],
             errors=len(errors),aligned=confident if sensor else None,during_actions=event_count if confident else None,
             callbacks=notifications,original=proof['counts'],trace=proof))
    return dict(method=digest(Path(__file__)),matcher=digest(Path(__file__).with_name('exception_trace.py')),
       base=base,attempts=records,
       comparable=all(not r['entry']['initial_delta']and r['entry']['matches_seed']and r['entry']['chapter']=='HardmodeChapter5'for r in records),
       caveat='These projections are evidence of cold game progress, not equal memory, clocks, random state or trajectories.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('out',type=Path);p.add_argument('attempts',nargs='*')
    a=p.parse_args()
    ids=[]
    for label in a.attempts:
        mode,name=label.split('/',1)
        if mode not in ('base','observed')or not name.isascii()or not name.replace('_','').isalnum():p.error('labels')
        ids.append((name,mode=='observed'))
    if len({k for k,_ in ids})!=len(ids):p.error('repeated attempts')
    result=analyze(a.root,ids)
    with a.out.open('x',encoding='utf8')as f:json.dump(result,f,allow_nan=False,sort_keys=True,indent=1)
    print('source',result['base']['save_delta'])
    for r in result['attempts']:print(r['tag'],r['entry'],r['outcome'],r['errors'],r['aligned'],r['during_actions'])
