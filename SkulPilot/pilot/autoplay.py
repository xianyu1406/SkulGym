"""Independent native-save player. Private copies only, never write to Steam.

Each round starts with an import into the game's own loader. Removing all
observation logs does not affect planning or re-import. A save is advanced only
by the game, then re-opened and checked before making it the next starting point.
"""
from __future__ import annotations
from pathlib import Path
from dataclasses import asdict
from contextlib import contextmanager
import argparse, datetime, json, os, re, shutil, sys, secrets, time
from . import client,sandbox
from .mission import Goal,World,Decision,plan,requirements,InconsistentGoal
from .config import CAPS
from .options import STYLES,TECH
from .invest import catalogue,legal,total
from .path_spending import plan as arrange
from .career import packs

def require(ok,why):
    if not ok:raise RuntimeError(why)

def write(path,obj):
    tmp=path.with_suffix('.part')
    with tmp.open('x',encoding='utf8')as out:json.dump(obj,out,ensure_ascii=False,allow_nan=False,indent=1)
    for i in range(12):
        try:tmp.replace(path);return
        except PermissionError:
            if i==11:raise
            time.sleep(.03)

def only_collection(world,goal,decision):
    return bool(decision.missing and goal.challenge is None and not decision.unresolved_allies and
        (goal.clear is None or world.normal and world.highest>=goal.clear) and
        (goal.dark is None or world.hidden>=goal.dark) and (not goal.emperor or world.emperor))

def level_budget(world,goal,decision):
    before=world.witch
    if not goal.buy_talents or world.continued or not world.tutorial or decision.next is None:
        return before,0
    if only_collection(world,goal,decision):return before,0
    if goal.challenge is not None and goal.witch_cap is None:return before,0
    ceiling=goal.witch_cap if goal.witch_cap is not None else CAPS
    if before==ceiling or not world.quartz:return before,0
    if not legal(before) or not legal(ceiling):
        # A valid older save may have different prerequisites. Preserve it.
        return before,0
    data=catalogue();dm=decision.next.difficulty
    hold=min(world.quartz,(20 if dm>=1 else 0)+(min(1250,world.quartz//6) if decision.missing else 0))
    # A fixed, conservative forecast is a prior, never credited to the wallet.
    options,_,_=arrange(data,dm,goal.style,before,ceiling,{},world.quartz,hold,None)
    check=total(data['costs'],options.levels)-total(data['costs'],before)
    require(check==options.spent and check<=world.quartz-hold,'天赋报价与可用预算不符')
    return tuple(options.levels),check

def stop_on_dark(goal,step):
    # A requested dark-only challenge stops on the game's own credit. A
    # multi-run player can keep pursuing the rest of a longer mission.
    return step.ending=='dark' and (goal.challenge is not None or
        not goal.emperor and goal.equipment not in ('collect','targets') and
        (goal.clear is None or goal.clear<=step.difficulty))

def objective_proof(end,choice,status):
    # A credit already present on an imported save is insufficient evidence
    # of a new victory. Require both the actual fight and the game record.
    frame=end.get('frame',0)
    d=end.get('darkDefeatFrame',-1);k=end.get('emperorDefeatFrame',-1)
    dark=0<d<=frame and choice.difficulty>=0 and end.get('hiddenClear',-1)>=choice.difficulty
    king=0<k<=frame and bool(end.get('emperorCleared'))
    won=status=='victory'
    ok={'mirror':won,'dark':dark and not king and status=='dark_cleared',
        'emperor':king and won and not dark,'secret':dark and king and d<k and won}
    return dict(target=choice.ending,status=status,confirmed=bool(ok[choice.ending]),
                dark=dark,emperor=king,dark_frame=d,emperor_frame=k)

def mirror_receipt(initial,entry,terminal,live,choice):
    """An imported epilogue may already include the mirror clear for this run.

    Keep the ordinary award test. Only a fresh native king ending from a
    matching epilogue may finish with a flat counter. Never create an award.
    """
    old=World.observe(initial)
    level=choice.difficulty
    require(level>=0 and terminal['difficulty']==level and terminal['outcome']=='victory' and
            terminal['resultSource'] in ('UI.GameResult.ShowEndingResult','UI.EndingGameResult.Show')
            and terminal['hp']>0 and terminal['frame']>0,'没有游戏通关结算')
    require(live['highestMirror']>=level and (not old.continued or entry['wins']==old.wins),'未获得最终魔镜记录')
    basis='new_mirror_credit'
    if live['mirrorWins']<=old.wins:
        proof=objective_proof(terminal,choice,'victory')
        require(old.continued and old.normal and old.current==level and old.highest>=level
            and choice.intent=='current' and choice.ending in ('emperor','secret')
            and live['mirrorMode'] is True and live['selectedMirror']==level
            and live['highestMirror']==old.highest and live['emperor'] is True
            and entry.get('frame')==0 and entry.get('difficulty')==level
            and entry.get('chapter')==terminal.get('chapter')=='HardmodeChapter6'
            and not entry.get('resultSource') and entry.get('emperorDefeatFrame')==-1
            and entry.get('emperorCleared') is initial['emperor']
            and entry.get('wins')==terminal.get('wins')==live['mirrorWins']==old.wins>0
            and entry.get('clearedLevel')==terminal.get('clearedLevel')==old.highest
            and proof['confirmed'] and proof['emperor'],'未获得最终魔镜记录')
        basis='resumed_epilogue'
    return dict(basis=basis,difficulty=level,before=old.wins,at_result=live['mirrorWins'],
                highest=live['highestMirror'],emperor_frame=terminal.get('emperorDefeatFrame',-1))

def verify_ending_record(outcome,hot,cold):
    # A pre-existing story record cannot supply a missing fight. Conversely, a
    # fresh kill alone cannot prove that the ending persisted after returning.
    if not ('emperorEnding' in hot or 'emperorEnding' in cold):return
    if outcome['status']=='victory' and outcome['encounter']['emperor']:
        require(hot.get('emperorEnding') is True and cold.get('emperorEnding') is True,
                '国王剧情完成记录在独立重开时未保留')

def verify_epilogue(receipt,hot,cold):
    if receipt is None or receipt['basis']!='resumed_epilogue':return
    for snapshot in (hot,cold):
        view=World.observe(snapshot)
        require(not view.continued and view.normal and view.emperor and
                view.highest==receipt['highest']>=receipt['difficulty'] and
                view.wins==receipt['at_result']==receipt['before']>0 and
                receipt['emperor_frame']>0,'后章结算没有在独立存档中保留')

def assess_goal(world,goal,choice=None,outcome=None):
    """Keep long-term credit and a newly requested play-through separate.

    This is an end-of-run check on a cold native view. Prior run reports are
    never accepted as evidence for the selected challenge.
    """
    facts=requirements(world,goal)
    pending=[]
    if not facts.story:pending.append('story')
    if not facts.dark:pending.append('dark')
    if not facts.emperor:pending.append('emperor')
    if facts.missing:pending.append('equipment')
    if facts.unresolved_allies:pending.append('rescue')
    requested=goal.challenge is not None
    challenge=None
    if requested:
        ending=('secret' if goal.emperor else 'dark') if goal.dark is not None else ('emperor' if goal.emperor else 'mirror')
        confirmed=False
        seen=None
        if outcome is not None and choice is not None:
            end=outcome.get('end') or {}
            seen=end.get('difficulty')
            proof=objective_proof(end,choice,outcome.get('status'))
            stored=(world.hidden>=goal.challenge if ending=='dark' else world.normal and world.highest>=goal.challenge)
            if ending in ('emperor','secret'):stored=stored and world.emperor
            confirmed=bool(stored and outcome.get('arrived') is True and end.get('frame',0)>0 and
                           type(seen)is int and seen==choice.difficulty==goal.challenge and choice.ending==ending and
                           proof==outcome.get('encounter') and proof['confirmed'])
        challenge=dict(difficulty=goal.challenge,ending=ending,observed_difficulty=seen,confirmed=confirmed)
        if not confirmed:pending.append('challenge')
    return dict(goal_met=not pending,persistent_met=facts.complete,remaining=pending,
                missing=list(facts.missing),exclusions=list(facts.exclusions),unresolved_allies=facts.unresolved_allies,
                challenge=challenge)


def challenge_result(outcome,check):
    """Return the requested objective separately from the game terminal."""
    status=outcome['status']
    if status in ('victory','dark_cleared') and not check['goal_met']:
        status='objective_missed'
    why=[]
    if check['goal_met']:why.append('本局挑战和存档目标均已核实')
    else:
        if status=='objective_missed':why.append('本局已有结算，仍有指定目标未完成')
        if 'challenge' in check['remaining']:why.append('尚未核实本次指定难度和首领目标')
        if 'story' in check['remaining']:why.append('尚未取得目标难度的通关进度')
        if 'dark' in check['remaining']:why.append('尚未取得黑暗小骨的目标记录')
        if 'emperor' in check['remaining']:why.append('尚未取得国王击败记录')
        if check['unresolved_allies']:why.append('仍需解救 '+str(check['unresolved_allies'].bit_count())+' 名伙伴')
        if check['missing']:why.append('尚有指定装备未解锁')
    decision=Decision('done' if check['goal_met'] else status,None,(),tuple(why),tuple(check['missing']),
                      tuple(check['exclusions']),check['unresolved_allies'],check['goal_met'])
    return status,decision


def device_order(world,goal,step):
    # Activated machines stay on. The game decides what is unlocked when
    # entering the next castle. Neither the witch cap nor a record from
    # somebody else's previous run is used as an unlock table.
    if world.continued or step.difficulty<0 or goal.devices=='keep':return ()
    active={key for i,(key,_,_) in enumerate(TECH) if world.active&(1<<i)}
    allowed={key for i,(key,_,threshold)in enumerate(TECH)
             if world.available&(1<<i) or threshold<=world.highest}
    if isinstance(goal.devices,tuple):wanted=set(goal.devices)
    else:
        wanted=set(allowed)
        if goal.devices=='auto':
            # Omen increases the presence of risky equipment. Extra utility
            # depends on tolerance for run risk and the current build plan.
            tolerance={'survival':-.5,'time':.4,'balanced':0.,'collection':-.1}[goal.emphasis]
            tolerance+=sum(world.witch)/sum(CAPS)-.5
            if goal.style in ('shield','ghoul','survive'):tolerance-=.4
            if tolerance<=0:wanted.discard('OmenAmplifier')
    return tuple(k for k,_,_ in TECH if k in wanted&allowed-active)

def preferences(view,goal,decision):
    if goal.style not in STYLES:raise InconsistentGoal('未知风格')
    world=World.observe(view);step=decision.next
    require(step is not None,'没有可执行的任务')
    levels,price=level_budget(world,goal,decision)
    # No visit table, personal trajectory, or AI-authored progression needed.
    # Fractional completion and current balance are the only persistent signals.
    owned=len(world.owned);remaining=len(decision.missing)
    roster=max(1,len(world.missing)+owned)
    free=max(0,world.quartz-price)
    final=only_collection(world,goal,decision)
    reserve=0 if final else min(free,max(20 if step.difficulty>=1 else 0,round(min(free/4,600)*(1-sum(levels)/sum(CAPS)))))
    preference={'time':.8,'balanced':1.,'survival':.55,'collection':1.65}[goal.emphasis]
    targets=[x.split('|')[-1]for x in decision.missing]
    collection=dict(policy=goal.equipment,names=[],visits=[],target=targets,
                    reserve=reserve,rounds=0,average=0,remaining=remaining,fromState=True,collectionOnly=final,
                    required=list(decision.missing),eligible=roster,preference=preference)
    exclusions=set(decision.exclusions)
    if goal.equipment=='hold':exclusions.update(world.missing)
    blocked={v.split('|')[-1]for v in exclusions}
    _,bundles=packs()
    deny_groups=[k.split('|')[-1]for k,members in bundles.items()if set(members)&exclusions or
                 goal.equipment=='targets'and not set(members)&set(decision.missing)]
    # Never enable simultaneous collection of forbidden DLC items.
    devices=device_order(world,goal,step)
    settings={
        'PILOT_DEVICE_NAMES':','.join(devices),
        'PILOT_STYLE':goal.style, 'PILOT_DESTINATION':str(step.difficulty),
        'PILOT_WITCH_TARGET':','.join(map(str,levels)),
        'PILOT_ENDING':'emperor' if step.ending!='mirror' else 'mirror',
        'PILOT_RELIC':'collect' if step.ending in ('dark','secret') else 'skip',
        'PILOT_DARK_ONLY':'yes' if stop_on_dark(goal,step)else 'no','PILOT_COLLECTION':json.dumps(collection,separators=(',',':')),
        'PILOT_MYTH':'owned' if goal.equipment in ('collect','targets') else '',
        'PILOT_AVOID_ALTARS':','.join(sorted(deny_groups)),
        'PILOT_SKIP_GEAR':','.join(sorted(blocked))if goal.equipment!='hold'else '*',
        'PILOT_MOTION':'search','PILOT_AVOID':'forecast','PILOT_MOTIONLOG':'no',
        'RISK_USE':'yes','PILOT_EVIDENCE_ONLY':'yes'}
    for key in ('pool','dodge','reach','progression','traverse','stress','market','loadout','anticipation','opening','adapt','risk'):
        name={'traverse':'transit','progression':'progress'}.get(key,key).upper()
        file=sandbox.ROOT/'models'/(key+'.json')
        require(file.is_file(),'缺少模型 '+key)
        settings['PILOT_'+name]=str(file)
    return settings,dict(levels=levels,quoted=price,reserve=reserve,available=roster,owned=owned,
        collection_only=final,priority=preference,remaining=remaining,requested_devices=devices)

def valid_directory(p):
    f=Path(p).absolute()
    if f.resolve()!=f:raise ValueError('工作位置不能经过链接')
    for entry in (f,*f.parents):
        if entry.is_symlink() or (hasattr(entry,'is_junction') and entry.is_junction()):raise ValueError('不能通过目录链接写入存档')
    return f

def duplicate(original,destination):
    require(original.is_file()and original.stat().st_size>0,'存档副本为空')
    digest=client.digest(original)
    with original.open('rb')as inp,destination.open('xb')as out:shutil.copyfileobj(inp,out)
    require(client.digest(destination)==digest and client.digest(original)==digest and destination.stat().st_nlink==1,'存档复制时发生变化')
    return digest

@contextmanager
def environment(settings):
    old={k:v for k,v in os.environ.items()if k.startswith(('PILOT_','SKUL_'))or k=='RISK_USE'}
    inherited={k:v for k,v in old.items() if k in ('SKUL_HOME','SKUL_SOURCE')}
    try:
        for k in old:os.environ.pop(k,None)
        os.environ.update(inherited);os.environ.update(settings)
        yield
    finally:
        for k in (*settings,*inherited):os.environ.pop(k,None)
        os.environ.update(old)

@contextmanager
def launch(path,source,config):
    path=valid_directory(path);path.mkdir(parents=True,exist_ok=False)
    hold=path/'native-slot';hold.mkdir();(hold/'.pilot-private').write_text('private-v1',encoding='ascii')
    before=client.profile_hashes()
    original=duplicate(source,hold/'source.dat') if source is not None else None
    settings=config|{'PILOT_NATIVE':'copy'if original else 'blank','PILOT_LOG':str(path)}
    inst=client.Session(sandbox.prepare(),logs=path/'logs')
    try:
        with environment(settings),inst:
            require(inst.status.get('isolated') and tuple(inst.status.get('caps',()))==CAPS,'隔离或天赋目录核验失败')
            yield inst
    finally:
        safe=dict(unchanged=client.profile_hashes()==before,closed=inst.process is None,removed=not inst.bridge.exists(),
                  intact=source is None or client.digest(source)==original)
        write(path/'protection.json',safe)
        require(all(safe.values()),'原存档或进程隔离检查失败')

def inspect(directory,source):
    with launch(directory,source,{}) as game:
        state=game.call('inspect')['campaign']
        World.observe(state)
    write(directory/'observed.json',state)
    return state

def visible(s):
    return {k:s.get(k)for k in ('frame','chapter','room','stage','path','node','difficulty','hp','maxHp','gold','bones','darkQuartz','skull','nextSkull','traits','kills','bossKills','rescued','wins','clearedLevel','revives','why','outcome','stop','taken','damage','tech','hiddenClear','emperorCleared','darkDefeatFrame','emperorDefeatFrame','resultSource','machinesRequested','machinesConfirmed')}

def terminal_readout(mark,previous=None):
    """Account for UI input separately from the combat control clock."""
    a=mark['terminal']
    fields=('controls','queries','physical','committed','virtualOnly','firstVirtual','firstMask')
    require(all(type(a.get(k))is int for k in fields),'原版界面输入记录缺失')
    require(all(0<=a[k]for k in fields[:5])and
            a['virtualOnly']<=a['committed']<=a['queries']and
            a['physical']+a['virtualOnly']<=a['queries'],'界面按键计数冲突')
    k=a['firstMask']
    if a['virtualOnly']:
        require(0<=a['firstVirtual']<a['controls']and 0<k<262144 and k&3!=3 and k&12!=12,'界面按键来源无法确认')
    else:
        require(a['firstVirtual']==-1 and k==0,'出现无来源的界面输入')
    if previous:
        require(all(a[k]>=previous[k]for k in fields[:5])and
            (not previous['virtualOnly']or all(a[k]==previous[k]for k in fields[5:])),'界面核对序列中断')
    return {key:a[key]for key in fields}

def finish_native(game,directory,*,max_batches=150,max_seconds=180.):
    """A fast engine may exhaust a frame budget before a real-time UI wait.
    Use wall time only as a safety bound. Never set a scene or a result flag.
    """
    start=time.monotonic()
    terminal=None
    with (directory/'settlement.jsonl').open('x',encoding='utf8')as out:
        for turn in range(max_batches):
            if (directory.parent/'STOP').exists():
                raise RuntimeError('请求停止，未提交仍在结算的存档')
            if time.monotonic()-start>=max_seconds:break
            mark=game.call('settle',frames=600)
            elapsed=round(time.monotonic()-start,6)
            trace=dict(turn=turn,seconds=elapsed,scene=mark.get('scene'),home=mark.get('home'),
                       presses=mark.get('presses'),terminal=mark.get('terminal'))
            out.write(json.dumps(trace,allow_nan=False,separators=(',',':'))+'\n');out.flush()
            current=terminal_readout(mark,terminal)
            require(type(trace['home'])is bool and isinstance(trace['scene'],str),'界面状态不完整')
            require(0<=current['controls']-(terminal or {'controls':0})['controls']<=600,'界面更新数异常')
            terminal=current
            print('settling',turn,mark['scene'],mark['home'],flush=True)
            if mark['home']:
                require(mark['scene']in ('Castle','HardmodeCastle'),'回城场景无法确认')
                return dict(terminal,seconds=elapsed,scene=mark['scene'],home=True,batches=turn+1)
    raise RuntimeError('未能从结果界面正常返回城堡，未提交本次存档')

def reached_observation_boundary(s,target):
    """A private sample boundary. This function never issues a game command."""
    return bool(target and s.get('frame',0)>0 and s.get('chapter')==target
       and s.get('map') and s.get('hp',0)>0 and not s.get('blocked',True)
       and not s.get('dialogue',True) and not s.get('outcome') and not s.get('stop'))

def play(directory,source,initial,goal,decision,max_ticks,step=360):
    marker=os.environ.get('SKUL_SAMPLE_CHAPTER','')
    if marker:require(re.fullmatch(r'(?:Hardmode)?Chapter[1-6]',marker),'无效的观测截止点')
    state=World.observe(initial)
    env,plan_cost=preferences(initial,goal,decision)
    outcome='paused'
    with launch(directory,source,env)as game:
        same=game.call('inspect')['campaign']
        require(same==initial,'两次独立读取的存档状态不一致')
        write(directory/'departure.json',dict(current=initial,decision=decision.dump(),costs=plan_cost))
        begin=time.monotonic()
        s=game.call('resume')['state']
        entry=visible(s);receipt=None;terminal=None
        write(directory/'entry.json',s)
        require(s.get('frame')==0 and tuple(s['traits'])==state.witch,'原生入口天赋被改变')
        if state.continued:
            require(s['difficulty']==state.current,'续局难度不匹配')
            require((s.get('skull')or '')==(initial.get('first')or '')and (s.get('nextSkull')or '')==(initial.get('second')or ''),'续局头骨不匹配')
        from .clock_readout import Readout
        clock=Readout()
        last=-1;arrived=False
        with (directory/'progress.jsonl').open('x',encoding='utf8')as out:
            while True:
                seconds=clock.sample(s,time.monotonic())
                info=visible(s)
                info.update(activeSeconds=seconds,playSeconds=s.get("playSeconds"),healing=s.get("healing"))
                write(directory/'latest.json',info)
                out.write(json.dumps(info,ensure_ascii=False)+'\n');out.flush()
                if last!=s['room']or s['frame']%9600<step or s['outcome'] or s['stop']:
                    print(s['frame'],s['chapter'],s['room'],round(s['hp'],1),s['why'],flush=True)
                last=s['room']
                require(not s.get('sensorError'),'游戏观测失败')
                if s['chapter']and 'Chapter' in s['chapter']and s.get('map') and not arrived:
                    require(s['difficulty']==decision.next.difficulty,'实际进入难度与计划不一致')
                    arrived=True
                if s['outcome']:
                    outcome=s['outcome'];break
                if s['stop']:
                    expected=stop_on_dark(goal,decision.next)
                    cleared=objective_proof(info,decision.next,'dark_cleared')['confirmed']
                    outcome='dark_cleared' if expected and cleared and s['hp']>0 else 'stalled'
                    break
                if (directory.parent/'STOP').exists()or s['frame']>=max_ticks:break
                if reached_observation_boundary(s,marker):
                    write(directory/'boundary.json',dict(frame=s['frame'],room=s['room'],chapter=marker,
                         map=s['map'],health=s['hp'],source='game state at next input boundary'))
                    break
                if shutil.disk_usage(directory).free<500_000_000:raise OSError('剩余空间不足')
                n=min(step,max_ticks-s['frame']);prev=s['frame']
                s=game.call('auto',frames=n)['state']
                require(s['frame']==prev+n or s['outcome'] or s['stop'],'游戏帧不连续')
        end=game.call('inspect')['campaign'];write(directory/'result-view.json',end)
        if outcome in ('victory','death'):
            if outcome=='victory':
                require(s['resultSource'] in ('UI.GameResult.ShowEndingResult','UI.EndingGameResult.Show') and s['hp']>0,'没有游戏通关结算')
                if s['difficulty']>=0:
                    receipt=mirror_receipt(initial,entry,s,end,decision.next)
            terminal=finish_native(game,directory)
        after=game.call('export')['campaign']
        if outcome in ('victory','death'):require(not after['continued'],'仍处在上局房间，未提交本次存档')
        require((directory/'native-slot/checkpoint.dat').is_file(),'没有生成独立存档')
    write(directory/'post.json',after)
    meta=dict(status=outcome,arrived=arrived,end=visible(s),world=after,
        encounter=objective_proof(visible(s),decision.next,outcome),
        devices_observed=sorted(set(s.get('tech')or())-set(initial.get('activeTech',()))),
        devices_unconfirmed=sorted(set(plan_cost['requested_devices'])-set(s.get('tech')or())),
        seconds=round(time.monotonic()-begin,2))
    from .scene_reads import record as record_scene_reads
    if terminal is not None:meta['terminal_input']=terminal
    if receipt is not None:meta['mirror_receipt']=receipt
    meta['clock']=clock.result()
    record_scene_reads(directory,meta)
    write(directory/'episode.json',meta)
    return meta

def check_commit(before,hot,cold,decision,goal,ended):
    old=World.observe(before);now=World.observe(cold)
    if ended: require(not now.continued,'结算后重新打开时仍在上局')
    require((now.active&old.active)==old.active and (now.available&old.available)==old.available,'魔镜科技进度倒退')
    require(now.hidden>=old.hidden and (not old.emperor or now.emperor),'隐藏首领进度倒退')
    if goal.equipment=='hold':require(old.owned==now.owned,'禁止解锁时装备发生变化')
    if goal.equipment=='targets':require(now.owned-old.owned<=set(decision.missing),'出现非指定装备解锁')
    require(old.owned<=now.owned and not (set(decision.exclusions)&(now.owned-old.owned)),'不允许的永久装备变化')
    require(old.allies&now.allies==old.allies,'救援进度丢失')
    require(now.highest>=old.highest and now.wins>=old.wins and (not old.normal or now.normal),'通关进度倒退')
    require(all(a<=b for a,b in zip(old.witch,now.witch)),'天赋进度倒退')
    if not goal.buy_talents:require(now.witch==old.witch,'禁止升级时天赋发生变化')
    if goal.witch_cap:require(all(a<=b for a,b in zip(now.witch,goal.witch_cap)),'超过天赋上限')
    required='tutorial normalEnding highestMirror mirrorWins rescued witch unlocked emperor hiddenLevel continued activeFlags availableFlags'.split()
    if any('emperorEnding'in x for x in (before,hot,cold)):
        require(all(type(x.get('emperorEnding'))is bool for x in (before,hot,cold)),'缺少国王剧情状态')
        required.append('emperorEnding')
    if hot['continued']:required+='chapterIndex stageIndex nodeIndex pathIndex first second health essence'.split()
    if ended:required+='darkQuartz gold bones heartQuartz'.split()
    delta=[k for k in required if hot[k]!=cold[k]]
    require(not delta,'重新打开存档后进度不符 '+str(delta))
    # Mid-room balances may include pickups after the last game checkpoint.
    # Always plan from the values actually retained by the game on a cold open.
    return {k:dict(live=hot[k],save=cold[k])for k in ('gold','darkQuartz','bones','heartQuartz')
            if k in hot and k in cold and hot[k]!=cold[k]}

def verify_handoff(before,home,cold,decision,goal,ended,source,side):
    # Always keep the strict reader check for ordinary cases. The only alternate
    # comparison is an exact new observation of the same loaded mirror castle.
    from .phase_verification import conditional,same_phase,verify_stage
    if not conditional(before,home,cold,ended):
        changes=check_commit(before,home,cold,decision,goal,ended)
        for field in ('tech','activeTech'):
            require(home.get(field)==cold.get(field),'科技清单与读取结果不一致')
        return changes,None
    opened,loaded,frames,reference=verify_stage(side,source,cold,launch=launch,
        preferences=preferences,write=write)
    match=same_phase(before,home,cold,opened,loaded,ended)
    # No value is written into cold or the checkpoint. Check all fields in the
    # independent phase, including the very flag which differed at the title.
    changes=check_commit(before,home,loaded,decision,goal,ended)
    match.update(controls=frames,source=reference)
    write(side/'phase-check.json',match)
    return changes,match

def pursue(source,goal,*,limit=0,max_ticks=1400000,folder=None,observe_only=False):
    if source is not None:source=Path(source).resolve(strict=True)
    target=valid_directory(folder or (sandbox.WORK/'campaigns'/(datetime.datetime.now().strftime('run%Y%m%d%H%M%S')+'-'+secrets.token_hex(3))))
    if limit<0 or not 1<=max_ticks<=1800000:raise ValueError('局数或步数上限错误')
    target.mkdir(parents=True,exist_ok=False)
    print('工作目录',target,flush=True)
    write(target/'goal.json',asdict(goal))
    if source is not None:
        duplicate(source,target/'opening.dat')
        source=target/'opening.dat'
    snap=inspect(target/'initial',source)
    count=0;summary=[]
    while True:
        world=World.observe(snap)
        result=plan(world,goal)
        assessment=assess_goal(world,goal)
        write(target/'plan.json',result.dump())
        if observe_only or result.action not in ('start','resume'):status=result.action;break
        if limit and count>=limit or (target/'STOP').exists():status='paused';break
        count+=1
        print('第',count,'局',result.action,result.next,'仍缺装备',len(result.missing),flush=True)
        turn=target/('play-%04d'%count)
        outcome=play(turn,source,snap,goal,result,max_ticks)
        file=turn/'native-slot/checkpoint.dat'
        cold=inspect(target/('reopen-%04d'%count),file)
        differences,phase=verify_handoff(snap,outcome['world'],cold,result,goal,
                outcome['status']in ('victory','death'),file,target/('phase-%04d'%count))
        verify_ending_record(outcome,outcome['world'],cold)
        verify_epilogue(outcome.get('mirror_receipt'),outcome['world'],cold)
        if outcome['status']=='dark_cleared':
            require(outcome['encounter']['confirmed'] and cold['hiddenLevel']>=result.next.difficulty,'黑暗小骨未完成存档核验')
        observed=World.observe(cold)
        assessment=assess_goal(observed,goal,result.next,outcome)
        if phase is not None:
            require(client.digest(file)==phase['source'],'阶段核验所用副本发生变化')
        candidate=target/'next.dat'
        checkpoint=duplicate(file,candidate)
        if phase is not None:
            require(checkpoint==phase['source'],'复核与提交之间文件变化')
        candidate.replace(target/'latest.dat')
        require(client.digest(target/'latest.dat')==checkpoint,'最新存档校验失败')
        source=target/'latest.dat'
        snap=cold
        item=dict(run=count,difficulty=result.next.difficulty,ending=result.next.ending,status=outcome['status'],
            highest=cold['highestMirror'],wins=cold['mirrorWins'],owned=len(cold['unlocked']),rescued=cold['rescued'],
            checkpoint_changes=differences,encounter=outcome['encounter'],devices_observed=outcome['devices_observed'],
            devices_unconfirmed=outcome['devices_unconfirmed'],verified=True,assessment=assessment)
        if 'terminal_input'in outcome:item['terminal_input']=outcome['terminal_input']
        if 'mirror_receipt'in outcome:item['mirror_receipt']=outcome['mirror_receipt']
        if 'emperorEnding'in cold:
            item['king_progress']=dict(ending_before=world.emperor,
                ending_saved=observed.emperor,run_flag_after=cold['emperor'],
                defeat_this_run=outcome['encounter']['emperor'])
        if 'clock'in outcome:item['clock']=outcome['clock']
        if phase is not None:
            item['phase_verification']=phase
        if 'scene_reads' in outcome:
            item['scene_reads']=outcome['scene_reads']
        summary.append(item)
        write(target/'report.json',dict(runs=summary,latest='latest.dat',status='replanning',
            assessment=assessment,goal_met=assessment['goal_met'],game_status=outcome['status']))
        print('结算',item,flush=True)
        if not item.get('scene_reads',{}).get('verified',True):
            # Reopen and commit have already completed. Keep the genuine result
            # but never initiate another trial after a failed observation check.
            print('场景读取未通过核查。保留已验证保存点，暂停下一局。',flush=True)
            status='observation_failed'
            result=plan(observed,goal)
            break
        if goal.challenge is not None:
            status,result=challenge_result(outcome,assessment)
            break
        if outcome['status']not in ('victory','death'):
            status=outcome['status']
            result=plan(observed,goal)
            break
    write(target/'report.json',dict(status=status,runs=summary,latest='latest.dat'if summary else None,
          game_status=summary[-1]['status'] if summary else None,goal_met=assessment['goal_met'],
          assessment=assessment,decision=result.dump()))
    print('结束',status,'已验证',count,'局',flush=True)
    return target

def main():
    p=argparse.ArgumentParser(description='使用游戏原生存档副本，识别进度并自主游玩')
    src=p.add_mutually_exclusive_group(required=True)
    src.add_argument('--source',type=Path,help='要读取的游戏存档，原件保持不变')
    src.add_argument('--blank',action='store_true',help='从完整教学开始')
    p.add_argument('--goal',type=Path,required=True,help='目标与限制 JSON')
    p.add_argument('--runs',type=int,default=0,help='本次出发局数上限，0 表示以目标为终点')
    p.add_argument('--inspect',action='store_true',help='只查看状态并制订计划')
    p.add_argument('--ticks',type=int,default=1400000)
    p.add_argument('--name',help='新建的本地工作目录名')
    from .guard_runtime import select, MODES
    p.add_argument('--runtime',choices=MODES,default='standard',
        help='standard 保留原启动方式，guarded 增加单实例资源保护，single 另指定一个 Unity 作业线程，scene-check 全量核对，scene 对场景读取抽检')
    a=p.parse_args()
    if a.name is not None and not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',a.name):p.error('工作目录名无效')
    goal=Goal.parse(json.loads(a.goal.read_text(encoding='utf-8-sig')))
    if a.runtime!='standard':
        from .guard_runtime import pre_copy
        pre_copy()
    stops=[Path(os.environ[k])/'STOP'for k in ('SKUL_LAB','SKUL_EVIDENCE','SKUL_REGISTER')if os.environ.get(k)]
    with select(a.runtime,stops):
        pursue(a.source,goal,limit=a.runs,max_ticks=a.ticks,observe_only=a.inspect,
               folder=(sandbox.WORK/'campaigns'/a.name)if a.name else None)
if __name__=='__main__':main()
