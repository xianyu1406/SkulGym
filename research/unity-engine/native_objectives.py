"""Independent objective and purchase receipts for a previously sealed native run.

Only finished reports are read. A prior trajectory is never forwarded to the
player. A zero-turn completion is kept separate from in-game evidence.
"""
import gzip
import json
import struct
from pathlib import Path
import sys
from persistent_offers import reconcile,read,sha,require

def status(state):
    return dict(level=state['highestMirror'],wins=state['mirrorWins'],
        emperor=state['emperorEnding'],dark=state['hiddenLevel'],rescue=state['rescued'],
        amount=state['darkQuartz'],traits=sum(state['witch']),continued=state['continued'],
        pool=len(state['unlocked']),missing=len(state['missing']),devices=sorted(state['activeTech']))

def normalized(request):
    # The independent runner explicitly serializes optional defaults.
    return {**dict(targets=[],exclude=[],challenge=None,style='auto',witch_cap=None,emphasis='balanced'),**request}

def settled(old,new,config):
    a=set(old['unlocked']);b=set(new['unlocked'])
    return dict(previous=status(old),current=status(new),retained=not(a-b),removed=sorted(a-b),
        acquired=sorted(b-a),no_spend=config['equipment']=='hold',pool_kept=a==b,
        same_traits=old['witch']==new['witch'],change=new['darkQuartz']-old['darkQuartz'],
        tech_entered=sorted(set(new['activeTech'])-set(old['activeTech'])),
        tech_exited=sorted(set(old['activeTech'])-set(new['activeTech'])))

def audit(base,tag):
    require(tag.replace('_','').isascii() and tag.replace('_','').isalnum(),'label')
    d=base/'独立交互玩家27';vault=base/'原生轨迹27';g=vault/tag
    doc=d/(tag+'.plan.json');a=d/(tag+'.review.json');v=read(a);q=read(doc)
    final=g/'report.json';report=read(final);source=vault/q['input'];goal=base/'同档换目标27'/('goal%d.json'%q['recipe'])
    identity=q['rule'];initial=g/'initial/observed.json'
    require(v['study']==sha(doc) and v['report']==sha(final)and q['runs']==1 and v['label']==tag and
        v['goal']==identity['file']==sha(goal)and normalized(read(goal))==read(g/'goal.json')and
        v['start']==identity['source']==sha(source/'latest.dat')==sha(g/'opening.dat')and not(source/'latest.dat').samefile(g/'opening.dat')and
        identity['cold']==sha(source/'reopen-0001/observed.json') and read(initial)==read(source/'reopen-0001/observed.json'),'binding')
    old=read(initial);cfg=read(goal)
    x=dict(label=tag,task=q['recipe'],control=identity['program'],review=sha(a),file=v['start'],protocol=sha(doc),
      before=identity['planned'],proposed=identity['proposed'],ending=identity['ending'],policy=cfg['equipment'],
      packet=sha(final),won=bool(v['game_status']=='victory'),goal_reached=v['met'],terminal=v['game_status'],
      status=v['status'],technical=v['technical'],next_action=report['decision']['action'],after=report['decision']['next'],
      remaining=v['remaining'],rounds=v['trials'],costs=dict(cpu=sum(c['cpu']for c in v['hosts']),
         seconds=sum(c['elapsed']for c in v['hosts']),peak=max(c['peak'] for c in v['hosts'])))
    if v['trials']==0:
        require(identity['planned']=='done' and report['goal_met']and not report['runs']and not list(g.glob('play-*'))
                and not(g/'latest.dat').exists(),'zero turn')
        x.update(progress=settled(old,old,cfg),receipt=None)
        return x
    require(v['trials']==len(report['runs'])==1,'start count')
    f=g/'play-0001';newpath=g/'reopen-0001/observed.json';latest=g/'latest.dat';new=read(newpath)
    raw=f/'episode.json';r=read(raw);warm=r['world']
    intent=read(f/'departure.json')
    require(intent['decision']['action']==x['before'] and intent['decision']['next']['difficulty']==v['chosen']==x['proposed']
             and v['cold']==sha(newpath)and v['checkpoint']==sha(latest)==sha(f/'native-slot/checkpoint.dat') and
             v['controls']==sha(f/'actions.bin') and v['states']==sha(f/'states.jsonl.gz') and
             r['status']==v['game_status'] and r['clock']==v['clock']and r['arrived'],'receipts')
    tape=[k[0]for k in struct.iter_unpack('<I',(f/'actions.bin').read_bytes())]
    require(len(tape)==v['clock']['controls']==r['end']['frame'],'horizon')
    with gzip.open(f/'states.jsonl.gz','rt',encoding='utf-8-sig')as readings,(f/'decisions.jsonl').open(encoding='utf8')as bids:
        proof=reconcile(map(json.loads,readings),map(json.loads,bids),tape,old['unlocked'],warm['unlocked'],new['unlocked'])
    expected=settled(old,new,cfg)
    require(expected['same_traits'] and expected['retained'] and expected['acquired']==proof['added']==sorted(v['additions'])
        and (not expected['no_spend'] or expected['pool_kept']),'pool')
    x.update(progress=expected,receipt=proof,
        inputs={k:sha(f/k)for k in ('actions.bin','decisions.jsonl','states.jsonl.gz','episode.json','departure.json')},
        cold=v['cold'],saved=v['checkpoint'],hardware=v['hosts'],clock=v['clock'],encounter=v['encounter'],arrived=r['arrived'],
        reached=r['end']['chapter'],hp=v['health'],read_input=v['observed'],unknown_input=v['unobserved'],input_errors=v['disagreements'],
        engine_exceptions=v['interface']['exceptions'])
    return x

def run(folder,tag):
    result=audit(folder,tag);out=folder/'独立交互玩家27'/(tag+'.independent.json')
    doc=dict(code=sha(Path(__file__)),accounting=sha(Path(__file__).with_name('persistent_offers.py')),observation=result,
        scope='Only an empirical test of frozen in-game decisions and retained native effects, not an independent estimate of outcome probability.')
    if out.exists():require(read(out)==doc,'repeat')
    else:
        with out.open('x',encoding='utf8')as f:json.dump(doc,f,indent=1,sort_keys=True,ensure_ascii=False,allow_nan=False)
    print(tag,result['status'],result['terminal'],result['technical'],result['goal_reached'],result['progress']['acquired'],
          result['receipt']['summary']if result['receipt']else 'no departure')
if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2])
