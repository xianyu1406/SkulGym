"""Persistent, paid development of a new independent character.
Stage selection and the preset simulator are deliberately separate from earned progress.
"""
from __future__ import annotations
import re,json,hashlib
from pathlib import Path
from pilot.config import mode,witch_levels,CAPS
from pilot.options import talents,allowed
from pilot.sandbox import ROOT
from pilot.invest import catalogue,objective,frontier,pick,legal,total
def roster():
    file=ROOT/'models/merchant.json'
    return json.loads(file.read_bytes())['entries'] if file.is_file() else {}
def packs():
    path=ROOT/'models'/'merchant.json'
    if not path.is_file():return {},{}
    info=json.loads(path.read_bytes())
    return info.get('mythology',{}),info.get('groups',{})
def active_groups(wallet,banned=(),setting='auto'):
    entries,groups=packs()
    allowed=set(wallet.get('availablePacks',[]))
    disabled={v.casefold()for v in banned}
    if setting=='off'or '*'in disabled:return {}
    return {head:items for head,items in groups.items() if set(items)<=allowed and
        all(z.casefold()not in disabled and z.split('|')[-1].casefold()not in disabled for z in items)}
def choices(value,items,*,allow_unknown=False):
    """Accept a comma-separated exact ID list or an array, without silently converting typos to unlocks."""
    if not value:return []
    if isinstance(value,str):
        if value.startswith('['):value=json.loads(value)
        else:value=[k.strip()for k in re.split('[,，]',value)if k.strip()]
    if not isinstance(value,(tuple,list)):raise ValueError('装备清单需为数组或逗号分隔的 ID')
    names={}
    for pair in items:
        names[pair.lower()]=pair;names[pair.split('|')[-1].lower()]=pair
    selected=[]
    for entry in value:
        if type(entry)is not str or not entry or any(z in entry for z in [',','\t','\n','\r']):raise ValueError('装备 ID 错误')
        pair=names.get(entry.casefold())
        if pair is None:
            if allow_unknown and re.fullmatch('[a-zA-Z0-9_]+',entry):pair='Item|'+entry
            else:raise ValueError('不是本版本可以永久解锁的装备 '+entry)
        if pair not in selected:selected.append(pair)
    return sorted(selected)
def cleared_prefix(wallet):
    marks=wallet.get('clears',{});current=-1
    while current<=10 and str(current)in marks:current+=1
    return current
def empty(before):
    return before=={'darkQuartz':0,'unlocked':[],'previous':None}
def opening(before,policy,requested,dm,style,initial=(),limit=None,strategy=2):
    """Deterministic planning. DQ cost is charged only upon committing a valid episode."""
    if policy not in ('preset','earned'):raise ValueError('独立档案模式错误')
    requested=witch_levels(requested)
    previous=before.get('development')
    if previous and policy!='earned':raise ValueError('该档采用实赚成长，请用其他档案做自由开局')
    wallet=before.copy()
    if initial:
        if policy!='preset' or not empty(before):raise ValueError('自选初始装备池只用于首次自由开局，请给它一个新的独立档名')
        values=choices(initial,roster())
        wallet.update(unlocked=values,customStart=values)
    if policy=='preset':
        return wallet,requested,dict(type=policy,price=0,initial=list(initial))
    if previous is None and not empty(before):raise ValueError('从零成长须使用新档，或继续此前的实赚成长档')
    if dm>cleared_prefix(before):raise ValueError('尚未在这个档案中逐级解锁目标难度')
    if previous is None:previous={'levels':[0]*12,'spent':0,'episodes':0,'offers':{},'income':0}
    old=witch_levels(previous['levels'])
    if not legal(old):raise ValueError('成长档天赋前置关系无效')
    if not legal(requested):raise ValueError('实赚成长的上限须满足前置条件，每条天赋树的上级至少 1 级')
    if any(i>u for i,u in zip(old,requested)):raise ValueError('成长上限低于已购等级。若想降低等级，请使用新的自由开局档')
    data=catalogue()
    if previous['spent']!=total(data['costs'],old):raise ValueError('累计天赋支出与等级不一致')
    options,group=objective(data,dm,style)
    costs=[c[:k]for c,k in zip(data['costs'],requested)]
    curves=[v[:k+1]for v,k in zip(options,requested)]
    balance=before['darkQuartz']
    if type(balance)is not int or balance<0:raise ValueError('非法开局余额')
    # Preserve the next pair of machine fees, with a bounded share available to merchant offers.
    keep=min(balance,(20 if dm>=1 else 0)+min(1250,balance//6))
    if limit is not None:
        if type(limit)is not int or limit<0:raise ValueError('单局天赋预算必须为非负整数')
        keep=max(keep,balance-limit)
    presentation={}
    if strategy==2:
        from pilot.path_spending import plan
        best,shortfall,presentation=plan(data,dm,style,old,requested,previous,balance,keep,limit)
    elif strategy==1:best,shortfall=pick(frontier(costs,curves,old),balance,keep)
    else:raise ValueError('未知的天赋规划版本')
    if total(data['costs'],best.levels)-previous['spent']!=best.spent or best.spent>balance-keep:
        raise ValueError('天赋增量预算核对失败')
    development=dict(previous,levels=list(best.levels),spent=previous['spent']+best.spent)
    wallet.update(darkQuartz=balance-best.spent,development=development)
    return wallet,best.levels,dict(type=policy,price=best.spent,balance=balance,kept=keep,cap=list(requested),price_limit=limit,
        prior=list(old),after=list(best.levels),next_cost=shortfall,style=style,**presentation)
def review_opening(info,start):
    history=info.get('career')
    if not history:return 'development' not in start and not info.get('initial')
    before=info.get('before_profile')
    if not before:return False
    req=info['request']
    if history['type']=='earned':
        if req['techMask']&~allowed(req['difficulty'],req['clearedThrough']):return False
        if max([-1]+[int(k)for k in before.get('clears',{})])<req['clearedThrough'] and req['clearedThrough']>=0:return False
    intended,shape,calc=opening(before,history['type'],history.get('cap',req['traits']),req['difficulty'],info['style'],
        initial=history.get('initial',[]),limit=history.get('price_limit'),strategy=history.get('strategy',1))
    return intended==start and list(shape)==req['traits'] and calc==history
def collection_summary(wallet,goals=(),excluded=(),mythology='auto'):
    universe=set(roster())
    if goals:
        selected=set(choices(goals,universe))
    else:selected=universe
    disable={k.casefold()for k in excluded if k}
    selected={k for k in selected if k.casefold()not in disable and k.split('|')[1].casefold()not in disable and '*' not in disable}
    have=set(wallet.get('unlocked',[]));outstanding=selected-have
    universe_packs=set(wallet.get('availablePacks',[]))
    bundles=active_groups(wallet,excluded,mythology) if not goals else {}
    addons={q for values in bundles.values() for q in values}
    candidates=selected|addons
    return dict(total=len(universe),eligible=len(selected),owned=len(have&selected),missing=sorted(outstanding),
                pack_total=len(universe_packs),pack_eligible=len(addons),pack_owned=len(have&addons),pack_missing=sorted(addons-have),
                all_owned=len(have&candidates),all_eligible=len(candidates),complete=bool(candidates and not candidates-have),
                all_complete=bool(universe and not (universe|universe_packs)-have))
def shopping(before,style,policy,goals,banned):
    progress=before.get('development') or before.get('visits') or {}
    known=progress.get('offers',{})
    costs=before.get('development',{}).get('levels')
    account=before['darkQuartz'];episodes=progress.get('episodes',0)
    weight=0 if costs is None else 1-sum(costs)/sum(CAPS)
    # Expected future purchasing power conditions the opportunity cost of a permanent purchase.
    income=progress.get('income',0)/max(1,episodes)
    hold=20+round(min(account*.4,(income+1500)*.38)*weight)
    return dict(policy=policy,target=[z.split('|')[-1]for z in goals],names=list(known),visits=[int(known[q])for q in known],
        reserve=hold,rounds=episodes,average=max(0,round(income)),remaining=len(collection_summary(before,goals,banned)['missing']))
def carry(before,after,proof):
    if 'customStart'in before:after['customStart']=before['customStart']
    if 'mirror_wins'in before or proof.get('mirror_credit') and proof.get('carry_wins'):
        previous=max(before.get('mirror_wins',0),max([-1]+[int(k)for k in before.get('clears',{})])+1)
        after['mirror_wins']=previous+int(bool(proof.get('mirror_credit')))
    available=proof.get('available_packs')or before.get('availablePacks')
    if available:after['availablePacks']=sorted(set(available))
    key='development' if 'development' in before else 'visits'
    if key=='visits'and not proof.get('tracking_collection'):return
    old=before.get(key,dict(episodes=0,offers={},income=0))
    counts=old['offers'].copy()
    for name in proof.get('permanent_quotes',[]):
        counts[name]=counts.get(name,0)+1
    basis=old.get('income',0)+max(0,after['darkQuartz']-before['darkQuartz'])+proof.get('permanent_paid',0)
    after[key]=dict(old,offers=counts,episodes=old.get('episodes',0)+1,income=basis)

