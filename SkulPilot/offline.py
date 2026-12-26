"""Run local reproducibility checks without loading a game or archived binaries."""
from __future__ import annotations
from pathlib import Path
import hashlib,sys,tempfile,subprocess,os,json,gzip,collections,struct
from pilot.sandbox import ROOT,WORK
M=ROOT/'models';L=ROOT/'learning';C=ROOT/'src';F=L/'fixtures'

def checked(command):
    proc=subprocess.run([str(x) for x in command],cwd=ROOT,capture_output=True,
        env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',PILOT_MOTION='search'),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if proc.returncode:
        text=(proc.stdout+proc.stderr).decode('utf8','replace')
        raise RuntimeError('复核失败\n'+text[-1700:])
    return proc.stdout.decode('utf8','replace').strip()

def main():
    for test in ('test_mission.py','test_objectives.py','test_campaign.py','test_goal_receipt.py','test_guard_runtime.py','test_desk.py','test_controls.py'):
        checked([sys.executable,'-B',ROOT/'tests'/test])
    print('任意进度规划、科技边界、装备目标和重复挑战检查通过。',flush=True)
    checked([sys.executable,'-B',ROOT/'tests/test_core.py'])
    checked([sys.executable,'-B',ROOT/'tests/check_career.py'])
    print('从零成长的虚拟结算、个人装备池和解锁清单通过复核。',flush=True)
    print('档案、天赋、科技、回执和胜利条件的单元测试通过。',flush=True)
    home=Path(os.environ.get('WINDIR','C:/Windows'))
    csc=home/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    if not csc.is_file():raise RuntimeError('此项需要 Windows 上的 .NET Framework 4 编译器。')
    WORK.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=WORK,prefix='offline-') as folder:
        root=Path(folder)
        def build(name,main_type,*files):
            exe=root/(name+'.exe')
            checked([csc,'/nologo','/warn:0','/optimize+','/codepage:65001','/reference:System.Web.Extensions.dll','/main:SkulGym.'+main_type,'/out:'+str(exe),*files])
            return exe
        new=build('evidence','WindowCheck',C/'ImpactForecast.cs',C/'EffectMath.cs',L/'WindowCheck.cs')
        post=build('postscene','AftermathInputCheck',C/'BoundarySearch.cs',C/'AftermathInput.cs',ROOT/'tests/AftermathInputCheck.cs')
        print('结果界面与可行动场景切换',checked([post]),flush=True)
        keyboard=build('keyboard','DeviceAggregateCheck',C/'DeviceAggregate.cs',ROOT/'tests/DeviceAggregateCheck.cs')
        print('逐帧按键合并与未确认输入隔离',checked([keyboard]),flush=True)
        inp=root/'impact.bin'
        fixtures=json.loads(gzip.decompress((F/'impact_data.json.gz').read_bytes()))
        buf=b''.join(struct.pack('<85f',*q)for q in fixtures)
        if hashlib.sha256(buf).hexdigest()!='925db85fa43a6ff71d3e2e3d4560abfa5b2829bbff758b2de99a5861d1cc077c':
            raise ValueError('时序模型测试向量不一致')
        inp.write_bytes(buf)
        print('首次受伤时间与加算乘算',checked([new,M/'impact_time.json',inp]),flush=True)
        opt=build('objectives','BudgetChecks',C/'CollectionValue.cs',L/'BudgetChecks.cs')
        print('永久装备的目标与预算排序',checked([opt]),flush=True)
        slot=build('transport','InventoryChecks',C/'InventoryRoute.cs',C/'SlimeSlot.cs',L/'InventoryChecks.cs')
        source=gzip.decompress((F/'slots.tsv.gz').read_bytes())
        if hashlib.sha256(source).hexdigest()!='4f3161405eea6693d43eeeb72f3117a13736dbf005ab64d93585918fe89ef90c':
            raise ValueError('槽位证据不一致')
        (root/'slots.tsv').write_bytes(source)
        print('换位前缀与复制落点',checked([slot,root/'slots.tsv']),flush=True)
        contact=build('contact','ContactEstimateCheck',C/'ContactEstimate.cs',L/'ContactEstimateCheck.cs')
        print('相对位置和连续无效攻击',checked([contact]),flush=True)
        frontier=build('frontier','BudgetFrontierCheck',C/'BudgetFrontier.cs',L/'BudgetFrontierCheck.cs')
        print('整数档位与穷举',checked([frontier]),flush=True)
        quote=build('quote','Pilot',C/'BudgetFrontier.cs',C/'EffectMath.cs',C/'FragmentChoices.cs',L/'FragmentBehaviorCheck.cs')
        print('报价、共享骨粉和可达档位',checked([quote]),flush=True)
        cast=build('liquidity','LiquidityCheck',C/'LiquidUse.cs',L/'LiquidityCheck.cs')
        money=gzip.decompress((F/'coin.tsv.gz').read_bytes())
        if hashlib.sha256(money).hexdigest()!='8a09db26210341c65a637cfee26185cb6d0ccff8f6b005a3ed9654bf81a5cab5':
            raise ValueError('金币估值检查向量不一致')
        (root/'coin.tsv').write_bytes(money)
        print('金币消费影响预测',checked([cast,M/'opportunity.json',root/'coin.tsv']),flush=True)
        if '--quick'in sys.argv:
            print('快速检查通过。未执行旧版大规模离线重放。')
            return
        model=build('arc','ArcCheck',C/'TransitModel.cs',L/'ArcCheck.cs')
        sample=root/'landing.tsv'
        sample.write_bytes(gzip.decompress((F/'landing.tsv.gz').read_bytes()))
        print('跨地形模型推理比对',checked([model,M/'traverse.json',sample]),flush=True)
        check=json.loads((F/'checks.json').read_bytes())
        wanted=['risk.jsonl','forecast.jsonl','shelves.jsonl','offers.tsv','inscriptions.tsv']
        if (C/'Travel.cs').exists():wanted.append('travel.jsonl')
        if (L/'OpeningCheck.cs').exists():wanted.append('rotations.jsonl')
        if (L/'HeadCheck.cs').exists():wanted.extend(['rolecheck.jsonl','samples.jsonl','equipment.jsonl'])
        for name in wanted:
            data=gzip.decompress((F/(name+'.gz')).read_bytes());size=len(data.splitlines())
            if size!=check[name]['lines'] or hashlib.sha256(data).hexdigest()!=check[name]['digest']:raise ValueError('样本完整性检查失败 '+name)
            (root/name).write_bytes(data)
        if 'rolecheck.jsonl' in wanted:
            roles=build('roles','RoleCheck',L/'HeadForecast.cs',L/'HeadCheck.cs')
            role_scores=json.loads(checked([roles,L/'RoleReference.json',root/'rolecheck.jsonl']))
            if role_scores['cases']!=check['rolecheck.jsonl']['lines'] or role_scores['searches']!=role_scores['cases']*60:
                raise ValueError('交替决策实验数量不符')
            print(f"交替决策实验 {role_scores['cases']} 个状态，{role_scores['searches']} 种冷却和规划步长，最大分差 {role_scores['maxError']:.6g}。",flush=True)
        if 'travel.jsonl' in wanted:
            travel=build('travel','Trial',L/'OfflineMetrics.cs',C/'Navigation.cs',C/'Trajectory.cs',C/'Effort.cs',C/'Travel.cs',L/'TravelCheck.cs',C/'ArcShape.cs',C/'TransitModel.cs')
            rows=checked([travel,root/'travel.jsonl']).splitlines()
            summary=collections.Counter()
            for row in rows:
                status,key,_,swaps,expired=row.split()
                summary['/'.join((key.split('/')[0],status,expired))]+=1
            if len(rows)!=check['travel.jsonl']['lines'] or summary!=json.loads((ROOT/'研究/证据/可选绕路模拟.json').read_bytes()):
                raise ValueError('可选绕路重放与记录不符')
            print(f"可选绕路静态重放 {len(rows)} 组。采用平台路径后到达出口 {summary['2/ok/0']} 组。",flush=True)
        risk=build('single','RiskCheck',L/'OfflineMetrics.cs',C/'Risk.cs',L/'RiskCheck.cs')
        print('单帧风险模型',checked([risk,M/'risk.json',M/'risk-fixture.json',root/'risk.jsonl']),flush=True)
        forecast=build('timeline','ForecastCheck',C/'ForecastNet.cs',L/'ForecastCheck.cs')
        print('时序风险模型',checked([forecast,M/'forecast.json',root/'forecast.jsonl']),flush=True)
        if (C/'FutureRanks.cs').is_file() and (L/'RankCheck.cs').is_file():
            cost=build('ranks','Check',C/'FutureRanks.cs',L/'RankCheck.cs')
            print('双头觉醒估计',checked([cost,M/'income.json']),flush=True)
        if (C/'Exchange.cs').is_file() and (L/'ExchangeCheck.cs').is_file():
            cost=build('exchange','TradeCheck',C/'Exchange.cs',L/'ExchangeCheck.cs')
            print('精华代价测试',checked([cost]),flush=True)
        pieces=[C/(x+'.cs') for x in ('Valuation','Loadout','Shelf','Evolution','Pool')]+[L/'PoolCheck.cs']
        if (C/'Consequences.cs').is_file():pieces.append(C/'Consequences.cs')
        if 'rotations.jsonl' in wanted:
            opening=build('opening','OpeningCheck',*pieces,C/'Opening.cs',L/'OpeningCheck.cs')
            got=[json.loads(q) for q in checked([opening,M/'opening.json',M/'loadout.json',root/'rotations.jsonl']).splitlines()]
            basis=ROOT/'研究/证据'
            table=json.loads((basis/'开局头骨试算.json').read_bytes())['table']
            picked=json.loads((basis/'开局头骨核对.json').read_bytes())
            if len(got)!=len(picked) or {r['id']for r in got}!=set(picked):raise ValueError('开局编号不符')
            for r in got:
                if any(r[k]!=picked[r['id']][k] for k in ('head','next','cost')):raise ValueError('首选开局不一致')
                if r['id'] in table:
                    for old,pred in zip(r['rows'],table[r['id']],strict=True):
                        if any(abs(v-u)>.0001 for v,u in zip(old,pred,strict=True)):raise ValueError('开局估分不符')
            print('开局估计',len(got),'组，核对研究台中的',sum(len(v)for v in table.values()),'个候选分数。',flush=True)
        permit=build('permits','GateChecks',*pieces,L/'PermitCheck.cs')
        result=[json.loads(q) for q in checked([permit,M/'pool.json',M/'loadout.json',root/'inscriptions.tsv',root/'offers.tsv']).splitlines()]
        print(f"解锁基础检查通过。共 {len(result)} 个报价，逐个检查余额保留、个人排除和已解锁去重。",flush=True)
        if (F/'quotes.tsv.gz').exists():
            papers=ROOT/'研究/证据'
            ref=json.loads((papers/'永久解锁复核.json').read_bytes())
            matrix=json.loads((papers/'解锁候选.json').read_bytes())
            todo=gzip.decompress((F/'quotes.tsv.gz').read_bytes())
            if hashlib.sha256(todo).hexdigest()!=ref['fixture']:raise ValueError('报价数据摘要不符')
            for key in ('pool','loadout'):
                if hashlib.sha256((M/(key+'.json')).read_bytes()).hexdigest()!=ref[key]:raise ValueError('解锁展示使用了旧版估计 '+key)
            (root/'projection.tsv').write_bytes(todo)
            evaluate=build('projection','PoolProjection',*pieces,L/'QuoteCheck.cs')
            rows=[json.loads(z) for z in checked([evaluate,M/'pool.json',M/'loadout.json',root/'inscriptions.tsv',root/'projection.tsv']).splitlines()]
            if len(rows)!=ref['quotes'] or sum(int(r['allowed']) for r in rows)!=ref['accepted']:raise ValueError('预估报价数量不一致')
            for r in rows:
                display=matrix[r['item']]['projection']
                if bool(r['allowed'])!=(r['price'] in display['approved']) or any(abs(r[key]-display[key])>1e-5 for key in ('adjusted','expected','positive','n','tier','alternative')):
                    raise ValueError('长期估值或报价结论不一致 '+r['item'])
            print('永久解锁展示与算法一致。共',len(rows),'组历史报价。',flush=True)
        shelf=build('shelves','BasketMain',*pieces,C/'Basket.cs',L/'BasketCheck.cs')
        extras=['exhaustive'] if '--exhaustive' in sys.argv else []
        summary=json.loads(checked([shelf,root/'shelves.jsonl',M/'loadout.json',*extras]))
        if summary['budgets']!=4*check['shelves.jsonl']['lines'] or summary['mismatch']!=0:
            raise ValueError('货架决策与预算不一致')
        if extras and 'pairedChecks' in summary:
            ref=json.loads((ROOT/'研究/证据/双槽与背包核对.json').read_bytes())
            if summary!=ref:raise ValueError('双槽穷举记录不一致')
        print(f"商店预算测试 {summary['budgets']} 组，满背包穷举对照 {summary['exactChecks']} 组，超过容差 {summary['mismatch']} 组。",flush=True)
        if 'pairedChecks' in summary:
            print(f"另有 {summary['pairedChecks']} 组双铭刻选择通过独立对照，其中 {summary['actualPairs']} 组采用当时的可用金额。",flush=True)
        lab=build('lab','LabMain',*pieces,C/'Basket.cs',L/'BasketCheck.cs',L/'BudgetLab.cs')
        results=[json.loads(q) for q in checked([lab,ROOT/'研究/证据/货架输入.jsonl',M/'loadout.json']).splitlines()]
        worst=max(r['diff'] for r in results)
        print(f"商店推演复核 {sum(len(r['test']) for r in results)} 组，最大分差 {worst:.6g}。",flush=True)
    print('离线检查全部通过。这些检查不计入游戏胜率。')
if __name__=='__main__':main()

