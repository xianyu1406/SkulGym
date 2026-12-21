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
from .mission import Goal,World,Decision,plan,InconsistentGoal
from .config import CAPS
from .options import STYLES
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

def level_budget(world,goal,decision):
    before=world.witch
    if world.continued or not world.tutorial or decision.next is None:
        return before,0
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
    reserve=round(min(free/4,600)*(1-sum(levels)/sum(CAPS)))
    targets=[x.split('|')[-1]for x in decision.missing]
    collection=dict(policy=goal.equipment,names=[],visits=[],target=targets,
                    reserve=reserve,rounds=0,average=0,remaining=remaining)
    exclusions=set(decision.exclusions)
    if goal.equipment=='hold':exclusions.update(world.missing)
    blocked={v.split('|')[-1]for v in exclusions}
    _,bundles=packs()
    deny_groups=[k.split('|')[-1]for k,members in bundles.items()if set(members)&exclusions or
                 goal.equipment=='targets'and not set(members)&set(decision.missing)]
    # Never enable simultaneous collection of forbidden DLC items.
    settings={
        'PILOT_STYLE':goal.style, 'PILOT_DESTINATION':str(step.difficulty),
        'PILOT_WITCH_TARGET':','.join(map(str,levels)),
        'PILOT_ENDING':'emperor' if step.ending!='mirror' else 'mirror',
        'PILOT_RELIC':'collect' if step.ending in ('dark','secret') else 'skip',
        'PILOT_DARK_ONLY':'no','PILOT_COLLECTION':json.dumps(collection,separators=(',',':')),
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
    return settings,dict(levels=levels,quoted=price,reserve=reserve,available=roster,owned=owned)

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
    return {k:s.get(k)for k in ('frame','chapter','room','stage','path','node','difficulty','hp','maxHp','gold','bones','darkQuartz','skull','nextSkull','traits','kills','bossKills','rescued','wins','clearedLevel','revives','why','outcome','stop','taken','damage','tech','hiddenClear','emperorCleared')}

def play(directory,source,initial,goal,decision,max_ticks,step=360):
    state=World.observe(initial)
    env,plan_cost=preferences(initial,goal,decision)
    outcome='paused'
    with launch(directory,source,env)as game:
        same=game.call('inspect')['campaign']
        require(same==initial,'两次独立读取的存档状态不一致')
        write(directory/'departure.json',dict(current=initial,decision=decision.dump(),costs=plan_cost))
        begin=time.monotonic()
        s=game.call('resume')['state']
        write(directory/'entry.json',s)
        require(s.get('frame')==0 and tuple(s['traits'])==state.witch,'原生入口天赋被改变')
        if state.continued:
            require(s['difficulty']==state.current,'续局难度不匹配')
            require((s.get('skull')or '')==(initial.get('first')or '')and (s.get('nextSkull')or '')==(initial.get('second')or ''),'续局头骨不匹配')
        last=-1;arrived=False
        with (directory/'progress.jsonl').open('x',encoding='utf8')as out:
            while True:
                info=visible(s)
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
                    outcome='stalled';break
                if (directory.parent/'STOP').exists()or s['frame']>=max_ticks:break
                if shutil.disk_usage(directory).free<500_000_000:raise OSError('剩余空间不足')
                n=min(step,max_ticks-s['frame']);prev=s['frame']
                s=game.call('auto',frames=n)['state']
                require(s['frame']==prev+n or s['outcome'] or s['stop'],'游戏帧不连续')
        end=game.call('inspect')['campaign'];write(directory/'result-view.json',end)
        if outcome in ('victory','death'):
            if outcome=='victory':
                require(s['resultSource'] in ('UI.GameResult.ShowEndingResult','UI.EndingGameResult.Show') and s['hp']>0,'没有游戏通关结算')
                if s['difficulty']>=0:
                    require(end['highestMirror']>=s['difficulty'] and end['mirrorWins']>state.wins,'未获得最终魔镜记录')
            for turn in range(50):
                mark=game.call('settle',frames=600)
                print('settling',turn,mark['scene'],mark['home'],flush=True)
                if mark['home']:break
            else:raise RuntimeError('未能从结果界面正常返回城堡，未提交本次存档')
        after=game.call('export')['campaign']
        if outcome in ('victory','death'):require(not after['continued'],'仍处在上局房间，未提交本次存档')
        require((directory/'native-slot/checkpoint.dat').is_file(),'没有生成独立存档')
    write(directory/'post.json',after)
    meta=dict(status=outcome,arrived=arrived,end=visible(s),world=after,seconds=round(time.monotonic()-begin,2))
    write(directory/'episode.json',meta)
    return meta

def check_commit(before,hot,cold,decision,goal,ended):
    old=World.observe(before);now=World.observe(cold)
    if ended: require(not now.continued,'结算后重新打开时仍在上局')
    require(old.owned<=now.owned and not (set(decision.exclusions)&(now.owned-old.owned)),'不允许的永久装备变化')
    require(old.allies&now.allies==old.allies,'救援进度丢失')
    require(now.highest>=old.highest and now.wins>=old.wins and (not old.normal or now.normal),'通关进度倒退')
    require(all(a<=b for a,b in zip(old.witch,now.witch)),'天赋进度倒退')
    if goal.witch_cap:require(all(a<=b for a,b in zip(now.witch,goal.witch_cap)),'超过天赋上限')
    required='tutorial normalEnding highestMirror mirrorWins rescued witch unlocked emperor hiddenLevel continued'.split()
    if hot['continued']:required+='chapterIndex stageIndex nodeIndex pathIndex first second health'.split()
    delta=[k for k in required if hot[k]!=cold[k]]
    require(not delta,'重新打开存档后进度不符 '+str(delta))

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
        write(target/'plan.json',result.dump())
        if observe_only or result.action not in ('start','resume'):status=result.action;break
        if limit and count>=limit or (target/'STOP').exists():status='paused';break
        count+=1
        print('第',count,'局',result.action,result.next,'仍缺装备',len(result.missing),flush=True)
        turn=target/('play-%04d'%count)
        outcome=play(turn,source,snap,goal,result,max_ticks)
        file=turn/'native-slot/checkpoint.dat'
        cold=inspect(target/('reopen-%04d'%count),file)
        check_commit(snap,outcome['world'],cold,result,goal,outcome['status']in ('victory','death'))
        candidate=target/'next.dat'
        duplicate(file,candidate)
        candidate.replace(target/'latest.dat')
        source=target/'latest.dat'
        snap=cold
        item=dict(run=count,difficulty=result.next.difficulty,ending=result.next.ending,status=outcome['status'],
            highest=cold['highestMirror'],wins=cold['mirrorWins'],owned=len(cold['unlocked']),rescued=cold['rescued'],verified=True)
        summary.append(item);write(target/'report.json',dict(runs=summary,latest='latest.dat',status='replanning'))
        print('结算',item,flush=True)
        if goal.challenge is not None or outcome['status']not in ('victory','death'):
            status=outcome['status'];break
    write(target/'report.json',dict(status=status,runs=summary,latest='latest.dat'if summary else None,decision=result.dump()))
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
    a=p.parse_args()
    goal=Goal.parse(json.loads(a.goal.read_text(encoding='utf-8-sig')))
    pursue(a.source,goal,limit=a.runs,max_ticks=a.ticks,observe_only=a.inspect)
if __name__=='__main__':main()
