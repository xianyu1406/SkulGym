"""Strict comparison of two read phases, never a repair to native progression."""
from __future__ import annotations
import hashlib,json,os
from pathlib import Path
from .mission import World,Goal,plan

FIELDS={'availableFlags','tech'}

def differing(a,b):
    return sorted(k for k in set(a)|set(b)if k not in a or k not in b or a[k]!=b[k])

def exact_flags(v):
    for names,flags in [('tech','availableFlags'),('activeTech','activeFlags')]:
        labels=v.get(names)
        if not isinstance(labels,list)or any(not isinstance(k,str)or not k for k in labels):return False
        if type(v.get(flags))is not int or v[flags]<0 or len(labels)!=len(set(labels)) or len(labels)!=v[flags].bit_count():return False
    return (v['activeFlags']&v['availableFlags']==v['activeFlags']and set(v['activeTech'])<=set(v['tech']))

def conditional(old,home,cold,finished):
    """Only newly offered, still inactive technologies may have a phase witness."""
    if not finished or any(t.get('continued')for t in (home,cold)):return False
    if set(differing(home,cold))!=FIELDS:return False
    if not all(exact_flags(t)for t in (old,home,cold)):return False
    a,b,c=(t['availableFlags']for t in (old,home,cold))
    add=b&~c
    return bool(add and a&c==a and b&c==c and not(add&home['activeFlags'])and
        set(old['tech'])<=set(cold['tech'])<set(home['tech'])and
        set(old['activeTech'])<=set(cold['activeTech'])and cold.get('mirrorMode') is True and cold.get('normalEnding') is True)

def digest(v):
    data=json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    return hashlib.sha256(data.encode('utf8')).hexdigest()

def same_phase(old,home,cold,opened,loaded,finished):
    if not conditional(old,home,cold,finished):raise RuntimeError('非单独的阶段性科技差异')
    if differing(opened,cold):raise RuntimeError('重复打开的存档不一致')
    if differing(home,loaded):raise RuntimeError('同一魔镜城堡阶段仍有差异')
    return dict(type='same-phase-observation/v1',before=digest(cold),after=digest(loaded),
       disk_available=cold['availableFlags'],castle_available=loaded['availableFlags'],active=cold['activeFlags'],
       visible_only_in_castle=sorted(set(home['tech'])-set(cold['tech'])),readback='original checkpoint')

def verify_stage(path,source,cold,*,launch,preferences,write):
    """Use a fresh ephemeral copy with no purchases. Never export or continue this copy."""
    from .guard_runtime import select,configuration,pre_copy
    from .client import digest as sha
    held=configuration()
    state=World.observe(cold)
    if not(0<=state.selected<=state.cap)or state.continued:raise RuntimeError('复核起点不是已结算的原生城堡')
    goal=Goal(challenge=state.selected,buy_talents=False,devices='keep',equipment='hold')
    intent=plan(state,goal)
    if intent.next is None or intent.next.difficulty!=state.selected:raise RuntimeError('不能在同等难度观察城堡')
    env,costs=preferences(cold,goal,intent)
    if costs['quoted']or costs['requested_devices']or tuple(costs['levels'])!=state.witch:
        raise RuntimeError('复核不能有额外支出')
    # Never inherit an experimental reader from the game we are checking.
    roots=tuple(Path(os.environ[k])/'STOP'for k in ('SKUL_LAB','SKUL_EVIDENCE','SKUL_REGISTER')if os.environ.get(k))
    stops=(tuple(held[1])if held else roots)+(path.parent/'STOP',)
    expected=sha(source)
    with select('single',stops):
        pre_copy()
        with launch(path,source,env)as game:
            opened=game.call('inspect')['campaign']
            if differing(opened,cold):raise RuntimeError('重新读取的候选存档发生变化')
            write(path/'opened.json',opened)
            frame=game.call('resume')['state'];n=0;latest=None
            while True:
                if n!=frame['frame']or frame['outcome']or frame['stop']or frame.get('sensorError'):
                    raise RuntimeError('无法取得同阶段观测')
                if frame['chapter']=='HardmodeCastle' and frame.get('map')and frame.get('hasCollider')and frame.get('hp',0)>0:
                    latest=game.call('inspect')['campaign']
                    write(path/'castle.json',latest)
                    break
                if n>=9600 or any(p.exists()for p in stops)or frame['chapter']not in ('','Castle','HardmodeCastle'):
                    raise RuntimeError('未在复核范围内到达魔镜城堡')
                frame=game.call('auto',frames=30)['state'];n+=30
    if sha(source)!=expected or (path/'native-slot/checkpoint.dat').exists():
        raise RuntimeError('独立复核不得覆盖或导出检查点')
    return opened,latest,n,expected
