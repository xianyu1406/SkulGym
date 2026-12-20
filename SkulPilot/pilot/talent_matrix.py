"""Preset-independent test designs. In all cases equipment availability is controlled separately."""
from __future__ import annotations
import json,functools,itertools
from pilot.config import CAPS,witch_levels
def covering():
    # Twelve columns from the distinct directions of the affine plane over 11 levels.
    # Every ordered pair of member levels occurs before reducing the three-level columns.
    for a,b in itertools.product(range(11),repeat=2):
        row=[a,b]+[(a+k*b)%11 for k in range(1,11)]
        yield tuple(x if cap==10 else x*3//11 for x,cap in zip(row,CAPS,strict=True))
def legal(levels):
    return all(n==0 or i%4==0 or levels[i-1]>0 for i,n in enumerate(levels))
def template(i,raw):
    row=list(raw)
    for group in range(3):
        lo=4*group
        if (group+i)%2:
            for k in range(lo+1,lo+4):
                if not row[k-1]:row[k]=0
        else:
            for k in range(lo+3,lo,-1):
                if row[k]>0 and not row[k-1]:row[k-1]=1
    return tuple(row)
@functools.lru_cache(maxsize=1)
def expansion():
    variants=set()
    records=[]
    # Add very low and high point budgets explicitly. Keep each group reachable in the game.
    for i,raw in enumerate(list(covering())[1:]):
        h=i//12
        j=i%12
        q=template(i,raw)
        if h==0:
            low=[0]*12
            low[4*(j%3)]=1+(j//3)
            if j>=6:low[4*((j+1)%3)]=max(1,j-5)
            q=tuple(low)
        elif h==9:
            high=list(CAPS);high[j]-=1
            q=tuple(high)
        if q in variants or sum(q)in (0,sum(CAPS)):
            for change in range(1,11):
                other=list(q);other[(i%3)*4]=change
                if tuple(other)not in variants and sum(other)<sum(CAPS):
                    q=tuple(other);break
        if q in variants or not legal(q) or q!=witch_levels(q) or not 0<sum(q)<sum(CAPS):raise ValueError('变动加点设计异常')
        variants.add(q);records.append(q)
    if len(variants)!=120:raise ValueError('变动加点数量异常')
    grouped=[[]for _ in range(12)]
    ranked=sorted(records,key=lambda t:(sum(t),t))
    for k,x in enumerate(ranked):
        pos=(k%12+(k//12)*5)%12
        grouped[pos].append(x)
    return tuple(tuple(v)for v in grouped)
def assignments(dm):
    if not -1<=dm<=10:raise ValueError('难度越界')
    profiles=expansion()[dm+1]
    return [json.dumps(q,separators=(',',':')) for q in profiles]
def validate_modes(rows,dm,design):
    if not rows:raise ValueError('未登记试次')
    if any(len({r[k]for r in rows})!=1 for k in ['mode','style','motion','risk','tech','avoid','unlocks','limit']):
        raise ValueError('组内有未登记的变化')
    if design=='varied-v1':
        if [q['traits'] for q in rows]!=assignments(dm):raise ValueError('变动天赋未按预定顺序登记')
    elif design!='fixed' or len(set(q['traits'] for q in rows))!=1:
        raise ValueError('固定天赋在批次内变化')

