"""Portable coverage audit for independent conditions, exposure and attrition."""
from pathlib import Path
from collections import Counter,defaultdict
from statistics import mean
import json,sys
from coverage_core import analyze,require,tests as tests_coverage
from attrition import compare_stages,tests as tests_attrition
TITLES={'full':'完整','base':'B 原版','joint':'J 联合候选','gate':'G 只改机制','weights':'W 只换权重','no-neural':'全关网络',
        'no-time':'关闭时间预测','no-dodge':'关闭动态闪避','classical':'传统战斗','risk-out':'关闭即时风险',
        'forecast-out':'关闭短期预测','guard-out':'关闭追加防守','impact-out':'关闭受击时机','transit-out':'关闭平台移动'}
def rowname(k):return TITLES.get(k,k)
def compute(doc):
    req=doc['plan'];arms=doc['arms'];data=doc['rows'];part=doc['groups']
    require(len(set(arms))==len(arms)and len(req)==100 and set(req)==set(part['all']),'assignment')
    require(all(x['unit']in req and req[x['unit']]==x['assigned']and x['arm']in arms for x in data),'not enrolled')
    require(len(data)==len({r['source'] for r in data}),'repeated evidence')
    if 'held'in part:
        require(set(part['held']).isdisjoint(part['front'])and set(part['held']+part['front'])==set(req)and
            len(part['held'])==88 and len(part['front'])==12,'split')
    out={}
    for block,keys in part.items():
        items=[q for q in data if q['unit']in keys]
        summary=analyze(items,doc['left'],doc['right'],doc['dimensions'])
        summary.update(planned={k:dict(Counter(req[i][k]for i in keys))for k in doc['dimensions']})
        summary['assigned_n']=len(keys);summary['stages']=compare_stages(items,doc['left'],doc['right'])
        summary['stage_history']={s:{k:sum(int(r['stage_ref'][s][k])for r in items if r['stages'][s]['seen'])for k in ('fit','all')}for s in map(str,range(1,6))}
        summary['by_level']={str(level):{}for level in range(-1,11)}
        for k0 in arms:
            a=[q for q in items if q['arm']==k0]
            for lev,bins in summary['by_level'].items():
                group=[q for q in a if q['assigned']['tier']==lev]
                bins[k0]=dict(n=len(group),success=sum(q['success']for q in group))
        out[block]=summary
    return out
def fmt(q):return '—'if q is None else f'{q*100:.1f}%'
def made(q):return f"{q['wins']}/{q['terminal']}"if q is not None and q['terminal']else'—'
def display(titles,rows):
    return '\n'.join(['| '+' | '.join(titles)+' |','|---|'+'---:|'*(len(titles)-1)]+['| '+' | '.join(map(str,r))+' |'for r in rows])
def report(doc,data):
    orig=doc['label']=='original'
    left=doc['left'];right=doc['right'];a=rowname(left);b=rowname(right)
    title='原始四组实机的条件与到达情况'if orig else'新实机条件覆盖与未见组合'
    whole=data['all']
    lines=['# '+title,
        ('这 400 局是旧基准的复核，来自 100 个配对起点和四个版本。它们不计入新实机试验，也不提供新增独立样本。'if orig else
         f"本次已逐局核验 {whole['n']} 局，覆盖 {whole['conditions']} 个登记起点。{a}和{b}共有 {whole['stages']['paired']} 个已到终态的配对。补充诊断在前 12 个初始条件的部分成绩可见后登记，另外 88 个起点分开汇报。"),
        '## 哪些条件在参考资料里没有出现',
        '窄口径只看继续训练短期预测器的 41 局历史资料。宽口径看五类网络各自登记中出现过的全部 195 条不同历史轨迹，包含旧验证和旧留出。宽口径刻意保守，出现过不代表所有网络都从中训练过。两者都不能证明某项机制从未被程序员或其他模块见过。']
    exposure=[]
    for k,desc in [('tier','难度'),('talents','精确天赋向量'),('cross','难度与天赋向量的组合')]:
        pa,pb=[whole['planned'][z+'_'+k].get('outside',0)for z in ['fit','all']]
        exposure.append([desc,pa,pb,whole['assigned_n']])
    lines.append(display(['预先分配的条件','窄口径未出现','宽口径未出现','计划起点数'],exposure))
    lines.append('天赋条件逐项比较所有等级。只要天赋总点数不同就算未见的做法会漏掉同点数、不同分配的情况。难度按普通和魔镜 0 至 10 分开。如果一个难度在其他模块的历史清单里出现过，不能把它称为整个玩家从未见过的难度。')
    groups=whole['groups']
    pane=[]
    for k in doc['arms']:
        if k not in groups:continue
        q=groups[k];ref=q['assigned'];combined=ref['all_cross'];exact=ref['all_talents']
        pane.append([rowname(k),made(q['total']),made(ref['talents'].get('zero')),made(ref['talents'].get('partial')),made(ref['talents'].get('full')),
             made(exact.get('outside')),made(combined.get('outside'))])
    lines+=['## 以分配条件分组的通关数和已完成数',display(['处理','总计','零天赋','部分','满天赋','宽口径未见天赋','宽口径未见交叉条件'],pane),
        '空白表示尚无符合的完整样本。没有更改魔镜原生科技。各组的资源、实际难度和构筑可能不相同，比较时只取同一起点的成对结算。']
    by=whole['by_level']
    lines.append(display(['难度','每组登记']+[rowname(k)for k in doc['arms']],[
        ['普通'if k=='-1'else '魔镜 '+k,whole['planned']['tier'].get(k,0),*(f"{vals[i]['success']}/{vals[i]['n']}"if vals[i]['n']else'—'for i in doc['arms'])]for k,vals in sorted(by.items(),key=lambda pair:int(pair[0]))]))
    lines+=['## 配对比较的覆盖范围']
    fields=[('all','all','全部配对'),('all_talents','outside','宽口径未见天赋'),('all_cross','outside','宽口径未见交叉条件')]
    table=[]
    for block,name in [('front','前 12'),('held','后 88'),('all','全部')]:
        if block not in data:continue
        u=data[block]
        for focus,part,desc in fields:
            v=u['paired'][focus].get(part)
            if v:table.append([name,desc,v['n'],v['left'],v['right'],v['plus'],v['minus'],fmt(v['difference'])])
    lines+=[display(['起点段','条件','配对',a+'胜',b+'胜','仅左胜','仅右胜','胜率差'],table),
        '## 实际头骨组合',
        '首个交战组合要求同一房间相邻两次有效快照配置一致，第二次出现敌人且尚未清场。按家族去除进阶后缀，组合顺序不影响身份。只装备一颗的开局单列。参考资料中的任何已记录状态都能证明见过该组合。']
    rows=[]
    for k in doc['arms']:
        if k not in groups:continue
        known=groups[k]['realized'];g=known['all_opener']
        rows.append([rowname(k),*[made(g.get(x))for x in ['documented','new_combination','new_constituent','single','unknown']],made(known['all_any_new'].get('yes'))])
    lines.append(display(['处理','已见双头骨','成员已见的未见组合','含陌生成员','单头骨','无法判断','全程曾有未见双头骨'],rows))
    lines.append('头骨观察按宽口径报告。通关前的头骨会由策略选择并随战斗改变。能接触到新头骨的对局往往活得更久，不宜直接把这行胜率归因于头骨。全程一列可和其他列重叠。')
    lines+=['## 首领的到达、露出与击败',
       '到达按观察到该章首领战任一阶段或击败记录确认。进入房间与观察到最终阶段不同。未到达的局不作该首领战失败。通关率仍使用全部真实结算。第五章按难度区分普通与魔镜最终形态，隐藏首领属于另外的目标。']
    tab=[]
    for arm in (left,right):
        if arm not in groups:continue
        for k,v in groups[arm]['opportunities'].items():
            tab.append([rowname(arm),k,v['assigned'],v['reached'],v['target_seen'],v['achieved'],v['not_observed'],fmt(v['conditional_rate']),fmt(v['verified_fraction'])])
    lines.append(display(['处理','章','结算','遇到','看到终态首领','击败','没有遇到','击败 / 遭遇','击败 / 全体'],tab))
    lines+=['## 按到达情况分解胜场差',
        '把同一起点两条游戏放在一起。两边都到达、仅左边到达、仅右边到达和都没到达是四个互斥集合。对必经首领而言，整局胜场净差等于共同到达组的净差，加上只有左边到达时的左胜数，减去只有右边到达时的右胜数。每章是同一结果的不同切分，不能跨章累加。']
    split=[]
    for name,pack in whole['stages']['stages'].items():
        v=pack['target'];g=pack['milestone']
        split.append([name,v['pairs'],v['reach_both'],v['reach_left'],v['reach_right'],v['reach_neither'],v['net_both'],v['net_left']+v['net_right'],v['difference'],fmt(g['paired_conditional'])])
    lines.append(display(['章','配对','共遇','仅左遇','仅右遇','都未遇','共遇组净胜','仅单方到达组净胜','全部净胜','共同遭遇的击败率差'],split))
    lines+=['这些集合取决于策略行为和先前的战斗。不表示两个版本在同一时刻面对相同的头骨、生命或首领动作。各自遭遇后的条件比例与共同到达者的差值都只作描述，无法隔离单个首领算法的净作用。',
        '## 局限与复核',
        '早期死于第一章也计入全局失败。未见条件只相对于给定的轨迹清单，不验证任意玩家存档、未见几何布局或跨游戏迁移。房间名相同不保证地形相同。主效果、误差区间及多项消融按原预登记报告，本补充材料不重新选择版本。',
        '运行 python -B coverage_report.py 可在标准库环境核验配对、条件覆盖、到达分解和边界测试。[去标识逐局输入](cohort.json)与[完整分组结果](coverage.json)均可机器读取。']
    return '\n\n'.join(lines)+'\n'
def run(d):
    tests_coverage();tests_attrition()
    doc=json.loads((d/'cohort.json').read_bytes())
    results=compute(doc)
    for name,body in [('coverage.json',json.dumps(results,ensure_ascii=False,sort_keys=True,indent=1,allow_nan=False)+'\n'),('覆盖与泛化.md',report(doc,results))]:
        p=d/name
        if not p.exists():p.write_text(body,encoding='utf8',newline='\n')
        require(p.read_text(encoding='utf8')==body,'render mismatch')
    print('PASS support and opportunity',results['all']['n'],results['all']['stages']['paired'])
if __name__=='__main__':run(Path(__file__).resolve().parent)
