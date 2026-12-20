"""Independent AI progression. The default starts from its own earlier play."""
from pathlib import Path
import json,re
from pilot.sandbox import ROOT,WORK
def read_wallet(name,*,root=ROOT,work=WORK):
    if not re.fullmatch('[a-zA-Z0-9_-]{1,70}',name):raise ValueError('档案名不合法')
    file=work/'profiles'/(name+'.json')
    if not file.is_file():
        if name.lower() not in ('selected','verified'):return dict(darkQuartz=0,unlocked=[],previous=None)
        file=root/'models'/(name.lower()+'.json')
    value=json.loads(file.read_text(encoding='utf8'))
    if type(value.get('darkQuartz')) is not int or not 0<=value['darkQuartz']<2**31:
        raise ValueError('AI 档案的魔石余额格式错误')
    gear=value.get('unlocked')
    if not isinstance(gear,list) or not all(isinstance(x,str) and x.count('|')==1 and len(x)<=140 for x in gear) or len(gear)!=len(set(gear)):
        raise ValueError('AI 档案的已解锁物品格式错误')
    completed(value)
    return value

def completed(wallet):
    """Read only controller-certified endings. Selecting a difficulty is not a clear."""
    marks=wallet.get('clears',{})
    if not isinstance(marks,dict):raise ValueError('档案中的通关记录格式错误')
    for k,v in marks.items():
        if k not in [str(i) for i in range(-1,11)] or not isinstance(v,dict) or not re.fullmatch('[a-zA-Z0-9_-]{1,70}',str(v.get('run',''))) or not re.fullmatch('[a-f0-9]{64}',str(v.get('policy',''))):
            raise ValueError('缺少通关验证记录')
    return sorted(int(n) for n in marks)
def eligible(dm,wallet,carry=False):
    if dm<0:return -1
    return max([dm-1]+(completed(wallet) if carry else []))
def settle(prior,state,audit):
    if not audit['valid'] or audit['frames']!=state['frame']:raise ValueError('该局未通过核验')
    value=dict(darkQuartz=state['darkQuartz'],unlocked=state.get('unlocked') or [],previous=audit['name'])
    if not set(prior['unlocked'])<=set(value['unlocked']) or value['darkQuartz']<0:raise ValueError('独立档案读回错误')
    clears=dict(prior.get('clears',{}))
    if audit.get('cleared') and audit['outcome']=='victory' and state.get('outcome')=='victory':
        dm=audit['mode']
        if dm<0 or audit.get('mirror_credit'):
            clears.setdefault(str(dm),dict(run=audit['name'],policy=audit['policy']))
    if clears:value['clears']=clears
    completed(value)
    return value

