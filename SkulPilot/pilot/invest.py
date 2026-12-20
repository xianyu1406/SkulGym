"""Non-spending planner for a lower-bound talent build. Uses integer prices and native prerequisites.
The optimization objective is preference, not a predicted chance of winning.
"""
from __future__ import annotations
import argparse,functools,json,itertools,math
from dataclasses import dataclass
from pathlib import Path
from pilot.config import CAPS,TRAITS,witch_levels,mode
from pilot.options import STYLES,talents
from pilot.sandbox import ROOT
DATA=ROOT/'models/witch_prices.json'

def validate(costs,caps=CAPS):
    if len(costs)!=len(caps) or len(caps)%4:raise ValueError('天赋数据长度不正确')
    for code,limits in zip(costs,caps,strict=True):
        if len(code)!=limits or any(type(n)is not int or n<0 for n in code):raise ValueError('天赋费用表超出等级范围')

def catalogue(file=DATA):
    data=json.loads(Path(file).read_bytes())
    if data['build']!=20492693 or tuple(data['labels'])!=tuple(t.label for t in TRAITS):
        raise ValueError('天赋资料与当前游戏不匹配')
    validate(data['costs'])
    return data

@functools.lru_cache(maxsize=12)
def default_value(style):
    if style not in STYLES:raise ValueError('未知构筑风格')
    # How often would this incremental level be chosen across all non-zero
    # total point budgets? Preserve the same priorities as the main level planner.
    sequence=[talents('auto',style,n)for n in range(1,sum(CAPS)+1)]
    return tuple(tuple(sum(s[i]>=k for s in sequence)/len(sequence) for k in range(1,c+1))for i,c in enumerate(CAPS))

def profile(contexts,difficulty,style):
    key=('normal' if difficulty<0 and style=='auto' else style)
    group=contexts.get(key,{})
    source=contexts.get('normal' if difficulty<0 else 'auto',{})
    # Shrink rare preferences toward mode-wide observations.
    rate=group.get('rates',{});m=source.get('rates',{})
    n=group.get('groups',0)
    lam=n/(n+6.)if rate else 0.
    def p(name):
        value=m.get(name,.5)
        return min(1,max(0,lam*rate.get(name,value)+(1-lam)*value))
    scalar=[p('magic'),p('swap'),p('Balance')*p('skills'),p('swap')*(1-p('shield')),
            1-p('magic'),1.,p('Power'),1.,1.,p('essence'),p('Speed'),1.]
    return scalar,group
def objective(data,difficulty,style,empirical=True):
    values=default_value(style)
    relevance,group=profile(data['contexts'],difficulty,style)
    curves=[]
    for row,usage in zip(values,relevance,strict=True):
        # The use rate is a bounded correction. A rare effect can be valuable.
        amount=.65+.35*usage if empirical else 1.
        curves.append(tuple(itertools.accumulate((x*amount for x in row),initial=0.)))
    return curves,group

def legal(levels,caps=CAPS):
    return len(levels)==len(caps) and all(type(n)is int and 0<=n<=c and (i%4==0 or n==0 or levels[i-1]>0)for i,(n,c)in enumerate(zip(levels,caps)))
def total(costs,levels):
    return sum(sum(x[:n])for x,n in zip(costs,levels,strict=True))

@dataclass(frozen=True)
class Choice:
    levels:tuple[int,...]
    spent:int
    gain:float

def frontier(costs,curves,base):
    caps=tuple(map(len,costs))
    validate(costs,caps)
    if not legal(base,caps):raise ValueError('当前设置跳过了前置天赋。请先补齐，或从零级试算。')
    if len(curves)!=len(costs) or any(len(row)!=c+1 or not all(math.isfinite(u)for u in row) for row,c in zip(curves,caps,strict=True)):
        raise ValueError('天赋收益长度不正确')
    states={True:[Choice((),0,0.)]}
    # At each step, a more expensive partial plan with no better benefit and
    # the same next-level prerequisite is dominated under every remaining budget.
    for i,(rates,values,start)in enumerate(zip(costs,curves,base,strict=True)):
        table={True:{},False:{}}
        for useful,solutions in states.items():
            for value in range(start,len(rates)+1):
                if value and i%4 and not useful:continue
                fee=sum(rates[start:value])
                extra=values[value]-values[start]
                compatible=(value>0 or i%4==3)
                layer=table[compatible]
                for previous in solutions:
                    spent=previous.spent+fee;gain=previous.gain+extra
                    if spent not in layer or gain>layer[spent].gain+1e-12:
                        layer[spent]=Choice(previous.levels+(value,),spent,gain)
        states={}
        for compatible,items in table.items():
            if not items:continue
            high=-math.inf;options=[]
            for cost,choice in sorted(items.items()):
                if choice.gain<=high+1e-12:continue
                high=choice.gain;options.append(choice)
            states[compatible]=options
        if not states:raise ValueError('不存在满足前置条件的分配')
    return states[True]
def pick(routes,budget,reserve=0):
    if type(budget)is not int or type(reserve)is not int or not 0<=reserve<=budget:
        raise ValueError('预算和预留请用非负整数，预留不超过预算。')
    usable=budget-reserve
    for i,row in enumerate(routes):
        if row.spent>usable:
            if i==0:raise ValueError('余额不足以支付最低配置')
            return routes[i-1],row.spent-usable
    return routes[-1],None

def allocate(data,difficulty,style,budget,reserve=0,base=None,empirical=True):
    base=witch_levels('none'if base is None else base)
    values,group=objective(data,difficulty,style,empirical)
    options=frontier(data['costs'],values,base)
    result,next_cost=pick(options,budget,reserve)
    assert total(data['costs'],result.levels)-total(data['costs'],base)==result.spent
    return result,next_cost,group
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--budget',type=int,required=True)
    cli.add_argument('--reserve',type=int,default=0)
    cli.add_argument('--style',choices=tuple(STYLES),default='auto')
    cli.add_argument('--mode',default='dm10')
    cli.add_argument('--base',default='none')
    cli.add_argument('--no-usage',action='store_true')
    opts=cli.parse_args()
    lower=json.loads(opts.base) if opts.base.startswith('[') else opts.base
    q,gap,support=allocate(catalogue(),mode(opts.mode)[0],opts.style,opts.budget,opts.reserve,lower,not opts.no_usage)
    print(json.dumps(dict(traits=q.levels,cost=q.spent,unspent=opts.budget-q.spent,shortfall=gap,observed_groups=support.get('groups',0)),ensure_ascii=False))

