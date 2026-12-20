"""From an empty, independent wallet to the user's target.
Each session is finite. On each leg select an earned difficulty, allocate affordable
talents, pursue rescues and inspect measured receipts before doing anything further.
"""
from __future__ import annotations
import sys,copy,os,re,math,json,argparse,secrets,time
from pathlib import Path
from pilot.career import collection_summary,cleared_prefix,choices,roster,empty,review_opening
from pilot.options import allowed,choose_tech
from pilot.wallet import read_wallet,settle,eligible
from pilot.config import mode
import run
from run import WORK,valid_name,exclusive,parse_args,time_str,dump,read,src_hash
from pilot.audit import scan,sha
from series import new_seeds
NPCS=('狐狸','食人魔','德鲁伊','死亡骑士')
def title(x):return '普通' if x<0 else '魔镜 '+str(x)
def roster_text(bits):return '、'.join(s for j,s in enumerate(NPCS) if bits&(1<<j)) or '无'
def summary(wallet,target,collection,goals,blocked,ending,rescue=True,mythology='auto'):
    highest=cleared_prefix(wallet)
    pool=collection_summary(wallet,goals if collection=='targets' else [],blocked,mythology if collection=='collect'else'off')
    found=wallet.get('rescued',0)
    need_rescue=rescue and found!=15
    need_collect=collection in ('collect','targets') and bool(pool['missing'] or pool.get('pack_missing'))
    passed=highest>target
    endings=wallet.get('endings',{}).get(str(target),{})
    optional=ending!='mirror'
    need_dark=ending in ('dark','secret') and not endings.get('dark')
    need_emperor=ending in ('secret','emperor') and not endings.get('emperor')
    need_both=ending=='secret' and not endings.get('both')
    return dict(next_level=highest,goal=target,rescued=found,pool=pool,need_rescue=need_rescue,need_collect=need_collect,need_ending=need_both or need_dark or need_emperor,
                passed=passed,complete=bool(passed and not need_rescue and not need_collect and not (need_both or need_dark or need_emperor)))
def route(status,history):
    if status['need_rescue']:return -1,'救人和推进普通模式'
    if not status['passed']:return status['next_level'],'逐级挑战'
    if status['need_ending']:return status['goal'],'追加首领'
    # A late collection run is for unlock opportunities. Use actual visit and
    # income history to choose among already cleared modes.
    log={}
    for event in history:
        i=event['difficulty']
        if i>status['goal']:continue
        a=log.setdefault(i,[0,0,0,0,0])
        a[0]+=1;a[1]+=event['inputs'];a[2]+=event['offers'];a[3]+=event['income'];a[4]+=int(event['victory'])
    if not log:return status['goal'],'装备收集'
    total=sum(row[0]for row in log.values())
    def value(i):
        n,tick,seen,prof,wins=log[i]
        return (seen+prof/2500+wins+3)/(1+tick/260000)+.6*math.sqrt(math.log(total+1)/n)
    return max(log,key=value),'根据已玩各档的报价、收入和用时继续收集'
def checked(info,directory,wallet):
    if info['kind']!='play' or info['practice']or info.get('career',{}).get('type')!='earned' or info.get('before_profile')!=wallet:raise ValueError('成长档起点断链')
    start=read(directory/'start.json');end=read(directory/'end.json')
    if not review_opening(info,start):raise ValueError('加点收支未通过复核')
    proof=read(directory/'audit.json')
    if not proof['valid'] or info.get('audited')!=True or not proof.get('rescue_valid'):raise ValueError('结算或伙伴凭证未通过复核')
    req=info['request'];dm=req['difficulty']
    if req['rookie'] or req['skipStory'] or req['start']!=0 or req['chapter']!=0 or req['clues']!=0:raise ValueError('成长模式不允许练习起点')
    if dm>cleared_prefix(wallet)or dm>=0 and (req['clearedThrough']>max([-1]+[int(k) for k in wallet.get('clears',{})])or req['techMask']&~allowed(dm,req['clearedThrough'])):raise ValueError('进度和科技不匹配')
    for k,n in (('actions','actions.bin'),('trace','states.jsonl.gz')):
        if sha(directory/n)!=info[k]:raise ValueError('轨迹摘要错误')
    if proof['frames']!=info['inputs'] or proof['outcome']!=info['status'] or proof['policy']!=info['policy']:raise ValueError('游戏记录错配')
    if settle(start,read(directory/'latest.json'),proof)!=end:raise ValueError('独立档结算不一致')
    return dict(name=info['name'],difficulty=dm,seed=req['seed'],policy=info['policy'],victory=bool(proof['cleared']),outcome=info['status'],
        target=info.get('ending','mirror'),goals=proof.get('goal_met'),inputs=info['inputs'],offers=len(proof['permanent_quotes']),
        income=end['darkQuartz']-start['darkQuartz'],levels=req['traits'],tech=req['techMask'],price=info['career']['price'],
        begin=info['before_profile']['darkQuartz'],end=end['darkQuartz'],paid=proof.get('permanent_paid',0),
        gained=sorted(set(end['unlocked'])-set(start['unlocked'])),rescued=end.get('rescued',0),new_friends=proof['rescue_events'],
        in_castle=proof['castle_services'],trace=info['trace'],stamp=info['finished'])
def restore(profile,wallet):
    # Reconstruct the verified chain from the wallet pointer, including a cleanly
    # completed standalone session and sessions closed before the index was rebuilt.
    backwards=[];seen=set();account=wallet
    while account.get('previous'):
        tag=valid_name(account['previous'])
        if tag in seen:raise ValueError('成长档出现循环引用')
        seen.add(tag);folder=WORK/'runs'/tag;info=read(folder/'result.json')
        if info.get('profile','').casefold()!=profile.casefold() or read(folder/'end.json')!=account:raise ValueError('成长档和上局结算不匹配')
        if 'before_profile'not in info or 'development' not in account:raise ValueError('请使用新档或已验证的实赚成长档')
        account=info['before_profile']
        backwards.append(checked(info,folder,account))
    if not empty(account):raise ValueError('这里需要空档起步，不能导入自由开局档')
    return list(reversed(backwards))
def play(args,settings=None,rescue=True):
    target,rookie=mode(args.mode);profile=valid_name(args.profile)
    if rookie or args.kind!='play' or args.initial_gear or args.progression!='earned' or args.chapter!=1 or args.skip_story or args.start not in ('castle',None):raise ValueError('成长模式使用新空档、城堡起点和完整流程')
    if target<0 and args.ending!='mirror':raise ValueError('普通模式没有第六章的魔镜首领')
    if args.count<1 or args.count>100:raise ValueError('单批次数应为 1 到 100 局')
    name=valid_name(args.name or time.strftime('rise-%Y%m%d-%H%M%S'))
    if len(name)>64:raise ValueError('批次名过长')
    if settings is None:settings={}
    if not isinstance(settings,dict):raise ValueError('按档科技应为字典')
    start=read_wallet(profile)
    if 'development'not in start and not empty(start):raise ValueError('请输入未用过的档名，或恢复已有的实赚成长档')
    steps=restore(profile,start);goals=choices(args.goals,roster()) if args.goals else []
    bans=[v.strip()for v in args.exclude.split(',')if v.strip()]
    if args.unlocks=='targets'and not goals:raise ValueError('须指定要逐步收集的装备')
    def status():return summary(start,target,args.unlocks,goals,bans,args.ending,rescue,getattr(args,'mythology','auto'))
    path=WORK/'expeditions'/(profile+'.json');path.parent.mkdir(exist_ok=True,parents=True)
    def save():
        dump(path,dict(version=1,profile=profile,updated=time_str(),requested=target,ending=args.ending,gear_policy=args.unlocks,steps=steps,
                  checkpoint=status(),account=start))
    save()
    seeds=new_seeds(args.count)
    if args.seed is not None:seeds[0]=args.seed
    for i in range(1,args.count+1):
        current=status()
        if current['complete']:
            print('本次目标已经达成。',flush=True);break
        if (WORK/'STOP').exists()or (WORK/(name+'.stop')).exists():break
        level,reason=route(current,steps)
        spec=copy.copy(args);tag=name+'-%03d'%i
        if (WORK/'runs'/tag).exists():raise ValueError('已有同名实战记录，未覆盖')
        spec.mode='normal' if level<0 else 'dm'+str(level);spec.history='first';spec.count=1;spec.start='castle'
        spec.tech='auto' if level<0 else settings.get(str(level),args.tech if level==target else 'auto')
        spec.ending=args.ending if level==target and current['need_ending'] else 'mirror'
        if level<0:spec.ending='mirror'
        if spec.ending!='mirror'and eligible(level,start,True)>=1:
            spec.history='profile'
            if not current['passed'] and level>=2:spec.history='first'
            # Keep technology within the first-challenge mask even when revisiting a lower level.
            spec.tech=str(choose_tech(spec.tech,level,spec.style)&allowed(level))
        print(f'第 {len(steps)+1} 次出发  {title(level)}  {reason}  魔石 {start["darkQuartz"]}  已救 {roster_text(current["rescued"])}',flush=True)
        info=run.run(spec,tag,seeds[i-1])
        if info['status']=='user_stop':break
        if info.get('audited') is not True or not (WORK/'runs'/tag/'end.json').exists():
            print('记录未通过核验。本局不推进独立档，保留原始凭据。',flush=True);break
        step=checked(info,WORK/'runs'/tag,start)
        steps.append(step);start=read_wallet(profile)
        if start.get('previous')!=tag:raise ValueError('独立档案未指向本次结算')
        save();c=status();p=c['pool']
        print(f'结算  {tag}  {step["outcome"]}  天赋支出 {step["price"]}  余额 {start["darkQuartz"]}  解救 {roster_text(c["rescued"])}  收集 {p["all_owned"]}/{p["all_eligible"]}',flush=True)
    return read(path)
def main():
    first=argparse.ArgumentParser(add_help=False)
    first.add_argument('--phase-tech',type=json.loads,default={})
    first.add_argument('--rescue',choices=('all','opportunistic'),default='all')
    flags,left=first.parse_known_args();sys.argv=[sys.argv[0],*left]
    args=parse_args()
    with exclusive():play(args,flags.phase_tech,flags.rescue=='all')
if __name__=='__main__':main()
