"""SkulPilot. All real runs go through the local, isolated Windows player."""
import argparse,datetime,os,hashlib,json,sys,random,time,traceback,gzip,shutil,re,secrets
from pathlib import Path
from pilot.sandbox import WORK,ROOT,HOME,prepare,sha
from pilot.client import Session,running,profile_hashes
from pilot.config import RunConfig,witch_levels,mode,TRAITS,CAPS
from pilot.options import talents,choose_tech,verify_profile,STYLES
from pilot.audit import scan
from pilot.wallet import read_wallet,eligible,settle
from contextlib import contextmanager
import msvcrt
def dump(path,obj):
    temp=path.with_suffix('.writing')
    temp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=1),encoding='utf8')
    # Windows preview/read handles may not allow a concurrent atomic rename.
    for attempt in range(24):
        try:
            temp.replace(path)
            return
        except PermissionError:
            if attempt==23:raise
            time.sleep(min(.1,.005*(attempt+1)))
def read(path):
    return json.loads(path.read_text(encoding='utf8'))
def compress_experience(folder):
    path=folder/'experience.f32'
    if not path.is_file():return
    saved=folder/'experience.f32.gz'
    if saved.exists():return
    digest=sha(path)
    with path.open('rb') as i,gzip.open(saved,'xb',compresslevel=3) as o:shutil.copyfileobj(i,o)
    with gzip.open(saved,'rb') as i:
        if hashlib.file_digest(i,'sha256').hexdigest()!=digest:raise IOError('经验记录压缩校验失败')
    path.unlink()
def time_str():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
@contextmanager
def exclusive():
    WORK.mkdir(parents=True,exist_ok=True)
    with (WORK/'pilot.lock').open('a+b') as f:
        f.seek(0)
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise RuntimeError('已有本工具的 AI 在运行。')
        try:yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
def short(s):
    keys='frame room chapter map stage node path difficulty traits rookie clearedLevel wins tech hp maxHp shield gold bones darkQuartz quartz revives skull rank otherRank nextSkull skill1 skill2 items slots essence upgrades unlocked bossKills kills damage taken outcome normalFlag resultSource clues hiddenDoor hiddenSeen hiddenClear emperorCleared rescued freedHere rescueNearby castleServices why footX footY blocked dialogueName enemyCount riskChecks riskInputs pathsTested pathsChosen pathsLanded defensePlans defenseMoves anticipationActions conservedActions observedLocks predictedLock forecastDelay expectedStrike awakenCost otherCost inscriptions meals counters refunds rhythmDodges steerRequests steerSuccess dashSamples fieldPlans fieldFrames impactPlans impactSteps guardOpportunities guardChoices guardResponses reachProbes reachHits deaths'.split()
    return {k:s.get(k) for k in keys}
def valid_name(v):
    if not re.fullmatch('[A-Za-z0-9_-]{1,70}',v):raise ValueError(v)
    return v
def src_hash():
    checks={str(p.relative_to(ROOT)):sha(p) for p in sorted([*ROOT.glob('src/*.cs'),*ROOT.glob('pilot/*.py'),*ROOT.glob('models/*.json'),ROOT/'run.py',ROOT/'series.py',ROOT/'Build.ps1',ROOT/'bin/SkulGym.dll'])}
    return {'files':checks,'policy':hashlib.sha256(json.dumps(checks,sort_keys=True).encode()).hexdigest()}
def parse_args():
    ap=argparse.ArgumentParser()
    ap.add_argument('--mode',default='dm10')
    ap.add_argument('--traits',default='auto')
    ap.add_argument('--points',type=int)
    ap.add_argument('--tech',default='auto')
    ap.add_argument('--history',choices=['first','profile'],default='first')
    ap.add_argument('--seed',type=int)
    ap.add_argument('--name',type=valid_name)
    ap.add_argument('--profile',type=valid_name,default='selected')
    ap.add_argument('--start',choices=['entry','castle','boss','combat'],default=None)
    ap.add_argument('--chapter',type=int,default=1)
    ap.add_argument('--limit',type=int,default=1000000)
    ap.add_argument('--trace-detail',choices=('full','receipts'),default=os.environ.get('PILOT_TRACE_DETAIL','receipts'))
    ap.add_argument('--window',action='store_true')
    ap.add_argument('--ending',choices=('mirror','emperor','secret','dark'),default='mirror')
    ap.add_argument('--skip-story',action='store_true')
    ap.add_argument('--kind',choices=['dev','probe','evaluation','play'],default='dev')
    ap.add_argument('--sample',type=int,default=480)
    ap.add_argument('--style',default='auto',choices=list(STYLES))
    ap.add_argument('--count',type=int,default=1)
    ap.add_argument('--unlocks',choices=['curated','hold','collect','targets'],default='curated')
    ap.add_argument('--mythology',choices=('auto','off'),default='auto',help='全收集时尝试当前设备已拥有的扩展')
    ap.add_argument('--goals',default='',help='指定解锁清单，按逗号分隔')
    ap.add_argument('--initial-gear',default='',help='新的自由开局档的初始装备池，按逗号分隔')
    ap.add_argument('--progression',choices=['preset','earned'],default='preset')
    ap.add_argument('--witch-cap',type=int,default=None,help='每次出发前使用已赚魔石的天赋支出上限')
    ap.add_argument('--exclude',default='')
    ap.add_argument('--ablation',choices=('full','no-neural','no-time','no-dodge'),default='full')
    ap.add_argument('--avoid',choices=['reactive','forecast'],default='forecast')
    ap.add_argument('--motion',choices=['graph','search'],default='search')
    ap.add_argument('--risk',choices=['off','shadow','on'],default='on')
    return ap.parse_args()
def run(args,name,seed):
    folder=WORK/'runs'/valid_name(name)
    profile=WORK/'profiles'/(args.profile+'.json')
    prior=read_wallet(args.profile)
    dm,rookie=mode(args.mode)
    if rookie:raise ValueError('不使用新手减伤模式')
    if dm<0 and args.ending!='mirror':raise ValueError('额外首领需要魔镜，普通模式没有第六章')
    if args.kind=='evaluation' and args.ending!='mirror':raise ValueError('常规分档评测与额外首领路线分开记录')
    start=args.start or ('castle' if args.chapter==1 else 'entry')
    traits=talents(args.traits,args.style,args.points)
    if args.kind=='evaluation' and args.history!='first':raise ValueError('评测统一使用首次挑战时的科技范围')
    from pilot.career import opening,shopping,choices,roster,cleared_prefix
    custom=choices(args.initial_gear,roster()) if args.initial_gear else []
    goals=choices(args.goals,roster()) if args.goals else []
    if args.unlocks=='targets' and not goals:raise ValueError('请选择至少一件目标装备')
    if args.unlocks!='targets' and goals:raise ValueError('指定装备清单需要选择目标解锁模式')
    banned=[q.strip() for q in args.exclude.split(',') if q.strip()]
    if any(k.split('|')[1].casefold() in {z.casefold() for z in banned} for k in goals) or goals and '*'in banned:raise ValueError('解锁目标已在排除清单中')
    if args.kind=='evaluation' and (custom or goals or args.progression!='preset' or args.unlocks not in ('curated','hold') or 'customStart'in prior):
        raise ValueError('评测只使用预登记档案和收支方案')
    if args.progression=='earned' and (args.kind!='play' or start!='castle' or args.skip_story or args.chapter!=1):raise ValueError('实赚成长需要保留剧情并从城堡开始')
    wallet_before=prior
    prior,traits,career=opening(wallet_before,args.progression,traits,dm,args.style,custom,args.witch_cap)
    cart=shopping(prior,args.style,args.unlocks,goals,banned)
    history=eligible(dm,prior,args.history=='profile') if dm>=0 else None
    prior_wins=max(history+1,prior.get('mirror_wins',0)) if dm>=0 and args.progression=='earned' else None
    cfg=RunConfig(difficulty=args.mode,traits=traits,chapter=args.chapter,start=start,skip_story=args.skip_story,fps=60 if args.window else 0,cleared_through=history,wins=prior_wins)
    payload=cfg.payload(seed)
    payload['techMask']=choose_tech(args.tech,dm,args.style,history)
    practice=start in ('boss','combat') or args.chapter!=1 or args.kind=='probe'
    if practice and args.kind=='evaluation':raise ValueError('练习起点不计入评测')
    if not 1<=args.sample<=1200 or not 1<=args.limit<=1800000:raise ValueError('步数范围错误')
    if shutil.disk_usage(WORK).free<650_000_000:raise OSError('工作盘空间不足')
    inst=Session(prepare(),window=args.window,logs=folder/'logs')
    before=profile_hashes()
    folder.mkdir(parents=True,exist_ok=False)
    focused=args.trace_detail=='receipts' or args.kind=='evaluation'
    os.environ['PILOT_ABLATION']=args.ablation
    os.environ['PILOT_EVIDENCE_ONLY']='yes' if focused else 'no'
    os.environ.update(PILOT_LOG=str(folder),PILOT_STYLE=args.style,PILOT_ENDING='emperor' if args.ending!='mirror' else 'mirror',PILOT_RELIC='collect' if args.ending in ('dark','secret') else 'skip',PILOT_DARK_ONLY='yes' if args.ending=='dark' else 'no')
    from pilot.career import packs
    all_gear,groups=packs()
    skip={q.casefold()for q in banned}
    deny_groups=[head.split('|')[-1] for head,members in groups.items()
                 if any(q.casefold() in skip or q.split('|')[-1].casefold() in skip for q in members)]
    os.environ['PILOT_AVOID_ALTARS']=','.join(deny_groups)
    os.environ['PILOT_MYTH']='owned' if args.unlocks=='collect' and args.mythology=='auto' else ''
    os.environ['PILOT_COLLECTION']=json.dumps(cart,separators=(',',':'))
    os.environ.update(PILOT_POOL=str(ROOT/'models/pool.json'),PILOT_SKIP_GEAR=args.exclude,PILOT_MOTION=args.motion,PILOT_AVOID=args.avoid)
    os.environ['PILOT_DODGE']=str(ROOT/'models/dodge.json')if args.risk=='on' else ''
    os.environ['PILOT_REACH']=str(ROOT/'models/reach.json')if args.motion=='search' else ''
    os.environ['PILOT_PROGRESS']=str(ROOT/'models/progression.json')
    os.environ['PILOT_TRANSIT']=str(ROOT/'models/traverse.json') if args.motion=='search' else ''
    os.environ['PILOT_STRESS']=str(ROOT/'models/stress.json')
    os.environ['PILOT_MARKET']=str(ROOT/'models/market.json')
    os.environ['PILOT_LOADOUT']=str(ROOT/'models/loadout.json')
    os.environ['PILOT_ANTICIPATION']=str(ROOT/'models/anticipation.json') if args.risk=='on' else ''
    os.environ['PILOT_OPENING']=str(ROOT/'models/opening.json')
    os.environ.update(PILOT_ADAPT=str(ROOT/'models/adapt.json') if args.risk!='off' else '')
    os.environ.update(PILOT_RISK=str(ROOT/'models/risk.json') if args.risk!='off' else '',RISK_USE='yes' if args.risk=='on' else 'no')
    dump(folder/'start.json',prior)
    info=dict(name=name,ablation=args.ablation,trace_format='receipts-v1' if focused else 'detailed',profile=args.profile,history_policy=args.history,unlocks=args.unlocks,exclude=args.exclude,risk=args.risk,motion=args.motion,avoid=args.avoid,kind=args.kind,practice=practice,style=args.style,ending=args.ending,request=payload,start=start,
              started=time_str(),status='starting',window=args.window,budget=args.limit,**src_hash())
    info.update(carry_wins=args.progression=='earned',mythology=args.mythology,before_profile=wallet_before,career=career,collection=cart,target_gear=goals)
    archive=WORK/'builds'/info['policy']
    for rel,expected in info['files'].items():
        path=archive/rel
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():shutil.copyfile(ROOT/rel,path)
        if sha(path)!=expected:raise RuntimeError('版本冻结时文件发生变化')
    dump(folder/'plan.json',info)
    print('START',name,seed,args.mode,args.style,info['policy'][:10],flush=True)
    s=None
    t0=time.monotonic()
    try:
        with inst:
            if inst.status['version']!='v1.09.02.3a3' or not inst.status['isolated'] or tuple(inst.status['caps'])!=CAPS:
                raise RuntimeError('版本或隔离核验失败')
            info.update(version=inst.status['version'],isolated=True)
            s=inst.call('reset',**payload)['state']
            dump(folder/'entry.json',s)
            verify_profile(s,dm,payload['techMask'])
            if s.get('rescued',0)!=prior.get('rescued',0):raise RuntimeError('开局解救状态没有恢复')
            if (s['frame']!=0 or s['room']!=1 or s['difficulty']!=dm or s['rookie'] or tuple(s['traits'])!=cfg.traits or s['hp']!=s['maxHp'] or s['items'] or s['kills'] or s['bossKills'] or s['gold'] or s['darkQuartz']!=prior['darkQuartz'] or set(s['unlocked'] or ())!=set(prior['unlocked'])):
                raise RuntimeError('开局状态核验失败')
            print('ENTRY',s['chapter'],s['map'],s['tech'],s['hp'],s['darkQuartz'],flush=True)
            t=time.monotonic()
            visited=[]
            with (folder/'progress.jsonl').open('w',encoding='utf8') as f:
                last=None
                while True:
                    elapsed=time.monotonic()-t
                    r=short(s)|dict(elapsed=round(elapsed,2),fps=int(s['frame']/max(.01,elapsed)))
                    dump(folder/'latest.json',s)
                    f.write(json.dumps(r,ensure_ascii=False)+'\n')
                    f.flush()
                    if last!=s['room'] or s['outcome'] or s['stop'] or s['frame']%4800<args.sample:
                        print(r['frame'],s['room'],s['map'],s['hp'],s['kills'],s['skull'],s['gold'],s['why'],r['fps'],flush=True)
                    if last!=s['room']:
                        visited.append([s['room'],s['chapter'],s['map']])
                        last=s['room']
                    if s.get('sensorError'):raise RuntimeError('观测错误 '+s['sensorError'])
                    if s['rookie'] or s['difficulty']!=dm or tuple(s['traits'])!=cfg.traits:raise RuntimeError('难度或天赋变化')
                    if s['outcome']:
                        info['status']=s['outcome']
                        break
                    if s['stop']:
                        info['status']='dark_goal' if args.ending=='dark' and dm>=0 and s.get('hiddenClear',-1)>=dm and s['hp']>0 else 'stalled'
                        break
                    if s['frame']>=args.limit:
                        info['status']='limit'
                        break
                    if (folder/'STOP').exists() or (WORK/'STOP').exists() or (args.name and (WORK/(args.name+'.stop')).exists()):
                        info['status']='user_stop'
                        break
                    if profile_hashes()!=before:raise RuntimeError('正式档案发生变化，停止本轮')
                    if shutil.disk_usage(WORK).free<500_000_000:raise OSError('空间不足')
                    steps=min(args.sample,args.limit-s['frame'])
                    oldframe=s['frame']
                    s=inst.call('auto',frames=steps)['state']
                    if s['frame']!=oldframe+steps and not (s['stop'] or s['outcome']):raise RuntimeError('物理帧不连续')
            info['visited']=visited
    except BaseException as e:
        info.update(status='error',error=traceback.format_exc())
        raise
    finally:
        safe=dict(save_unchanged=before==profile_hashes(),game_exited=not running(),removed=not inst.bridge.exists(),profiles=len(before))
        info.update(finished=time_str(),seconds=round(time.monotonic()-t0,2),safety=safe)
        if s is not None:info['last']=short(s)
        if (folder/'decisions.jsonl').exists():info['decisions']=sha(folder/'decisions.jsonl')
        trace=folder/'states.jsonl'
        if trace.exists():
            compressed=trace.with_suffix('.jsonl.gz')
            with trace.open('rb') as i,gzip.open(compressed,'wb',compresslevel=5) as o:shutil.copyfileobj(i,o)
            info['trace']=sha(compressed)
            trace.unlink()
        elif (folder/'states.jsonl.gz').exists():
            info['trace']=sha(folder/'states.jsonl.gz')
        if (folder/'actions.bin').exists():
            info['actions']=sha(folder/'actions.bin')
            info['inputs']=(folder/'actions.bin').stat().st_size//4
        compress_experience(folder)
        dump(folder/'result.json',info)
        print('END',info['status'],safe,info['seconds'],flush=True)
        if not all(safe[x] for x in ['save_unchanged','removed','game_exited']):raise RuntimeError('保护核验未通过')
    if not practice and s is not None and info.get('trace'):
        checked=scan(folder,info)
        info['audited']=checked['valid']
        info['cleared']=checked['cleared']
        info['mirror_credit']=checked['mirror_credit']
        info['mode_complete']=checked['mode_complete']
        info['goal_met']=checked['goal_met']
        info['quest']=checked['quest']
        dump(folder/'audit.json',checked)
        dump(folder/'result.json',info)
        print('AUDIT',checked['valid'],checked['chapters'],checked['counter'],checked['violations'],checked['warnings'],flush=True)
    if not practice and info.get('audited') and info['status'] in ['victory','death','stalled','limit','dark_goal'] and info.get('inputs')==s['frame']:
        value=settle(prior,s,checked)
        dump(folder/'end.json',value)
        profile.parent.mkdir(exist_ok=True)
        dump(profile,value)
    return info
def main():
    args=parse_args()
    if args.count<1 or args.count>100:raise ValueError('局数应在 1–100 之间')
    with exclusive():
        for i in range(args.count):
            if (WORK/'STOP').exists() or (args.name and (WORK/(args.name+'.stop')).exists()):break
            name=args.name or time.strftime('play-%Y%m%d-%H%M%S')
            if args.count!=1:name+='-%03d'%(i+1)
            seed=args.seed if args.seed is not None else secrets.randbelow(1900000000)+10000
            r=run(args,name,seed)
            if r.get('audited') and args.initial_gear:args.initial_gear=''
            if r['status']=='user_stop' or r.get('audited') is False:break
if __name__=='__main__':main()
