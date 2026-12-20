"""A finite, user-started campaign. Only a verified ending opens the next step."""
from __future__ import annotations
import argparse,copy,json,re,secrets,sys,time
from pathlib import Path
from run import WORK,valid_name,parse_args,run,exclusive,read,dump,time_str,src_hash
from pilot.config import mode
from pilot.options import allowed,choose_tech
from pilot.wallet import read_wallet

def title(n):
    if n==-1:return '普通'
    if n==11:return '全部通过'
    return f'魔镜 {n}'

def level(rows):
    current=-1
    for step in rows:
        if current>10 or step['difficulty']!=current:raise ValueError('逐级挑战记录顺序不连续')
        if step['success']:
            if not step['verified'] or step['outcome']!='victory' or current>=0 and not step['mirror_credit']:raise ValueError('通关凭据不完整')
            current+=1
    return current

def load_run(profile,*,base=WORK):
    path=base/'journeys'/(valid_name(profile)+'.json')
    if not path.exists():return dict(version=1,profile=profile,steps=[])
    value=read(path)
    if value['version']!=1 or value['profile'].casefold()!=profile.casefold():raise ValueError('档案和逐级记录不匹配')
    level(value['steps'])
    return value

def selected_tech(dm,target,default,table,style):
    if dm<0:return 0
    setting=table.get(str(dm),default if dm==target else 'auto')
    if type(setting)==int:
        # A manual preset may contain a higher technology inherited in single-run
        # mode. Keep the subset available from the preceding milestone only.
        if setting<0 or setting>=1<<13:raise ValueError('科技选择越界')
        setting&=allowed(dm)
    return choose_tech(setting,dm,style)

def missing_settlement(info,proof):
    # Preserve an incomplete result in the attempt history without granting
    # a level, technology, currency or any equipment from the missing receipt.
    return (proof.get('mode',-1)>=0 and proof.get('valid') is False and proof.get('violations')==['mirror_completion']
        and proof.get('outcome')=='victory' and not proof.get('cleared') and not proof.get('mirror_credit')
        and info.get('audited') is False and info.get('cleared') is False and len(proof.get('principal_bosses',[]))==5
        and proof.get('source') in ('UI.GameResult.ShowEndingResult','UI.EndingGameResult.Show'))

def validate_step(info,proof,profile,dm):
    p=info['request']
    if (info['profile'].casefold()!=profile.casefold() or info.get('practice') or info.get('kind')!='play'
        or info['name']!=proof['name'] or proof['policy']!=info['policy'] or dm!=proof['mode'] or
        p['difficulty']!=dm or p['chapter']!=0 or p['start']!=0 or p['skipStory'] or p['rookie'] or
        p['clearedThrough']!=max(-1,dm-1) or p.get('techMask',0)&~allowed(dm) or
        (not info.get('audited') or not proof['valid']) and not missing_settlement(info,proof) or proof['frames']!=info.get('inputs')
        or proof['outcome']!=info['status'] or info.get('cleared')!=proof['cleared']):
        raise ValueError('逐级挑战的开局或结果校验失败')
    cleared=bool(proof['cleared'] and (dm<0 or proof['mirror_credit']))
    return dict(run=info['name'],difficulty=dm,seed=p['seed'],traits=p['traits'],tech=p['techMask'],style=info['style'],
        outcome=info['status'],verified=proof['valid'],success=cleared,mirror_credit=bool(proof.get('mirror_credit')),
        policy=info['policy'],frames=proof['frames'],hp=proof['ending_hp'],trace=info['trace'],finished=info['finished'])

def continue_journey(args,plan):
    profile=valid_name(args.profile)
    name=valid_name(args.name or time.strftime('path-%Y%m%d-%H%M%S'))
    if len(name)>64:raise ValueError('批次名不超过 64 个字符')
    if not 1<=args.count<=100:raise ValueError('每次尝试上限应在 1 到 100 之间')
    target,rookie=mode(args.mode)
    if rookie or args.start not in (None,'castle') or args.chapter!=1 or args.skip_story or args.kind not in ('play','dev') or args.ending!='mirror':
        raise ValueError('逐级挑战统一从城堡开始，保留剧情并进入常规结算')
    doc=load_run(profile)
    rows=doc['steps'];current=level(rows)
    dest=WORK/'journeys'/(profile+'.json')
    dest.parent.mkdir(parents=True,exist_ok=True)
    # Check the milestones on disk before continuing. A prior direct jump to
    # an advanced difficulty is never used to skip steps in this campaign.
    for step in rows:
        path=WORK/'runs'/valid_name(step['run'])
        if step!=validate_step(read(path/'result.json'),read(path/'audit.json'),profile,step['difficulty']):
            raise ValueError('逐级挑战的已保存结果与核验记录不一致')
    if 'opening' not in doc:doc['opening']=read_wallet(profile)
    if current>target:
        print('已完成本次目标',title(target),flush=True);return doc
    for i in range(1,args.count+1):
        if current>target or (WORK/'STOP').exists() or (WORK/(name+'.stop')).exists():break
        config=copy.copy(args);config.kind='play';config.start='castle';config.history='first'
        config.mode='normal' if current<0 else 'dm'+str(current)
        config.tech=selected_tech(current,target,args.tech,plan,args.style)
        episode=valid_name(name+'-%03d'%i)
        seed=secrets.randbelow(2050000000)+1 if args.seed is None else args.seed
        folder=WORK/'runs'/episode
        if folder.exists():raise ValueError('该批次名已存在，请换用新的名称')
        print('逐级挑战',title(current),i,'/',args.count,episode,flush=True)
        engine=src_hash()['policy']
        info=run(config,episode,seed)
        if info['status']=='user_stop':break
        if info['policy']!=engine:raise ValueError('本局启动期间控制版本发生变化')
        proof=read(folder/'audit.json')
        outcome=validate_step(info,proof,profile,current)
        rows.append(outcome)
        if not outcome['verified']:
            if (folder/'end.json').exists() or read(folder/'start.json')!=read_wallet(profile):
                raise ValueError('缺少结算回执且档案状态发生变化')
            doc.update(next=current,updated=time_str(),end=read_wallet(profile))
            dump(dest,doc)
            print('已记录本次尝试。魔镜结算回执不完整，不推进等级或结算收支。',flush=True)
            break
        current=level(rows);doc.update(next=current,updated=time_str(),end=read(folder/'end.json'))
        dump(dest,doc)
        print('已完成',current+1,'关，下一关',title(current),flush=True)
    return doc

def main():
    parser=argparse.ArgumentParser(add_help=False)
    parser.add_argument('--phase-tech',type=json.loads,default={})
    values,left=parser.parse_known_args()
    if not isinstance(values.phase_tech,dict):raise ValueError('科技方案格式不正确')
    sys.argv=[sys.argv[0],*left]
    args=parse_args()
    with exclusive():continue_journey(args,values.phase_tech)
if __name__=='__main__':main()

