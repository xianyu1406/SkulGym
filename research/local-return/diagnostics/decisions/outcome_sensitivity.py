"""Transparent finite-roster outcome accounting with incomplete pairs.
No stochastic assumption enters the missing-outcome bounds. They describe
the planned set, not a confidence statement about an unseen population.
"""
import json,sys
from pathlib import Path
from math import isfinite,comb,fsum
from itertools import product
from collections import Counter,defaultdict
from statistics import mean
def require(ok,msg):
    if not ok:raise ValueError(msg)
def valid(v):
    return v is None or type(v)in (int,bool)and v in (0,1)
def partial(dim,rows):
    require(dim and rows and all(isfinite(t)for t in dim.values()),'empty contrast')
    lo=[];hi=[];observed=[]
    for key,row in sorted(rows.items()):
        require(all(valid(row.get(k))for k in dim),'malformed outcome')
        terms=[(w,row.get(k))for k,w in dim.items()if w]
        score=sum(w*x for w,x in terms if x is not None)
        lower=score+sum(min(0,w)for w,x in terms if x is None)
        upper=score+sum(max(0,w)for w,x in terms if x is None)
        lo.append(lower);hi.append(upper)
        if lower==upper:observed.append(score)
    return dict(planned=len(rows),complete=len(observed),estimate=mean(observed)if observed else None,
                lower=mean(lo),upper=mean(hi),unresolved=sum(l!=h for l,h in zip(lo,hi)))
PRIMARY={'joint':1,'base':-1}
CONTRASTS={'J-B':PRIMARY,'weight':dict(base=-.5,weights=.5,gate=-.5,joint=.5),
        'gate':dict(base=-.5,weights=-.5,gate=.5,joint=.5),'interaction':dict(base=1,weights=-1,gate=-1,joint=1),
        'base_no_neural':{'base':1,'no-neural':-1},'no_neural_classical':{'no-neural':1,'classical':-1},
        **{k:{'base':1,k:-1}for k in ['risk-out','forecast-out','guard-out','impact-out','transit-out']}}
def construct(cases,cells,complete,errors,paused):
    require(len(set(cases))==len(cases)>0 and len(cells)==len(set(cells.values())),'roster')
    def key(q):
        k,c=q['case'],q['cell'];require(k in cases and c in cells.values(),'unknown assignment');return k,c
    terminal={}
    for q in complete:
        k=key(q)
        require(k not in terminal and q['verified']and q['status']in ('victory','death','stalled','limit')and valid(q['win'])and q['win']==(q['status']=='victory'),'invalid completion')
        terminal[k]=int(q['win'])
    failed=set();stops=set();identities=set();startup=0
    for expected,stream in [('error',errors),('user_stop',paused)]:
        for q in stream:
            k=key(q);a=(expected,k,q['attempt'])
            require(q['status']==expected and a not in identities,'duplicate attempt or wrong category')
            identities.add(a)
            if expected=='error':failed.add(k);startup+=int(q.get('stage')=='startup')
            else:stops.add(k)
    allrows={k:{}for k in cases};first={k:{}for k in cases};paused_missing={k:{}for k in cases}
    for cell in cells.values():
        for case in cases:
            k=case,cell;v=terminal.get(k)
            allrows[case][cell]=v
            first[case][cell]=0 if k in failed else v
            paused_missing[case][cell]=None if k in stops or k in failed else v
    stats=dict(terminal=len(terminal),error_events=len(errors),technical_assignments=len(failed),
        paused_events=len(paused),paused_assignments=len(stops),overlap=len(stops&failed),nonterminal=len((stops|failed)-terminal.keys()),
        resolved_after_error=len(failed&terminal.keys()),resolved_after_pause=len(stops&terminal.keys()),startup_errors=startup,
        sum_of_distinct_nonterminal_attempts=len(identities))
    result=dict(flow=stats,contrasts={},arms={})
    for label,rows in [('verified',allrows),('technical_as_loss',first),('exclude_interrupted',paused_missing)]:
        result['contrasts'][label]={k:partial(v,rows)for k,v in CONTRASTS.items()}
        result['arms'][label]={cell:partial({cell:1},rows)for cell in cells.values()}
    return result
def message(report):
    f=report['flow'];t=report['contrasts']
    def fmt(v):return '—' if v is None else f'{100*v:+.1f}'
    labels={'verified':'仅核验终态','technical_as_loss':'首次技术失败按未达成处理','exclude_interrupted':'凡有中断的分配均留空'}
    paragraphs=['# 暂停和中断会不会影响比较',
      f"当前可用于主分析的实机终态共 {f['terminal']} 条。另保留 {f['paused_events']} 条用户暂停和 {f['error_events']} 条技术中断，其中 {f['startup_errors']} 条发生在游戏输入之前。出现暂停和技术中断的分配有 {f['overlap']} 条重叠。这些尝试都计入成本，同一分配只保留一次合格终态。",
      f"技术中断后已有 {f['resolved_after_error']}/{f['technical_assignments']} 个分配获得真实结算。用户暂停后已有 {f['resolved_after_pause']}/{f['paused_assignments']} 个分配获得真实结算。仍有 {f['nonterminal']} 个曾经中断的分配没有合格终态。",
      '## 主问题的三种记账方式']
    table=['| 口径 | 已配齐 | 其中 J−B（百分点） | 全部计划起点的最低差 | 最高差 |','|---|---:|---:|---:|---:|']
    for k,word in labels.items():
        v=t[k]['J-B']
        table.append(f"| {word} | {v['complete']}/{v['planned']} | {fmt(v['estimate'])} | {fmt(v['lower'])} | {fmt(v['upper'])} |")
    paragraphs.append('\n'.join(table))
    paragraphs+=['J 为候选权重与新机制，B 为原权重与原机制。主分析只用实际核验终态。第二行检验启动和运行可靠性，把第一次未受人为暂停影响的尝试遇到技术错误视为未达成，即使后续重试成功也不改这行。它不把用户暂停算成失败。第三行把有过暂停或技术中断的分配全部留空，再查看其他自然完成的起点。三行能配齐的起点不同，差值之间不能直接作因果比较。',
      '## 未完成分配的界限',
      '下界和上界都按原计划的全部起点评价。每个未观察到的结果允许取 0 或 1，保留每个已核验结果，再按对比式中的系数分别取最小值和最大值。一侧已经完成的配对仍能收窄范围。这里没有把未执行的对局填成失败。两个端点是有限计划的可行范围，不能当作置信区间或对新存档的统计保证。',
      '完整数据还包括五项独立消融、全关与传统战斗、两因素主效应和交互项。复算命令为 python -B outcome_sensitivity.py。']
    return '\n\n'.join(paragraphs)+'\n'
def tests():
    for x in product((0,1,None),repeat=4):
        row=dict(zip(('base','weights','gate','joint'),x))
        for label,w in list(CONTRASTS.items())[:4]:
            expected=[sum(v*r for v,r in zip(w.values(),choice))for choice in product(*[(row[k],)if row[k]is not None else (0,1) for k in w])]
            y=partial(w,{'i':row});assert min(expected)==y['lower']and max(expected)==y['upper']
    cells={v:v for v in set().union(*(w.keys()for w in CONTRASTS.values()))}
    win=dict(case='u',cell='joint',verified=True,status='victory',win=1)
    lost=dict(case='u',cell='base',verified=True,status='death',win=0)
    stop=dict(case='u',cell='joint',attempt=1,status='user_stop')
    err=dict(stop,status='error',stage='startup')
    counts=construct(['u','v'],cells,[win,lost],[err],[stop])
    assert counts['contrasts']['verified']['J-B']['estimate']==1
    assert counts['contrasts']['technical_as_loss']['J-B']['estimate']==0
    assert counts['contrasts']['exclude_interrupted']['J-B']['complete']==0
    assert counts['flow']['overlap']==1 and counts['flow']['nonterminal']==0
    assert construct(['u'],cells,[win,lost],[],[stop])['contrasts']['technical_as_loss']['J-B']['estimate']==1
    for subset in ([win,win],[dict(win,verified=False)],[dict(win,status='user_stop')]):
        try:construct(['u'],cells,subset,[],[])
        except ValueError:pass
        else:raise AssertionError('accepted corrupted records')
    print('PASS exhaustive incomplete factorial tests and distinct pause/error accounting')
def write(d,save=False):
    get=lambda f:json.loads((d/f).read_bytes())
    info=get('attempt_index.json');result=construct(info['cases'],info['mapping'],get('units.json'),info['errors'],info['pauses'])
    for file,body in [('sensitivity.json',json.dumps(result,ensure_ascii=False,sort_keys=True,indent=1,allow_nan=False)+'\n'),('中断和缺失界限.md',message(result))]:
        p=d/file
        if save and not p.exists():p.write_text(body,encoding='utf8',newline='\n')
        require(p.read_text(encoding='utf8')==body,'changed result '+file)
    return result
if __name__=='__main__':
    tests();print('PASS',write(Path(__file__).resolve().parent)['flow'])
