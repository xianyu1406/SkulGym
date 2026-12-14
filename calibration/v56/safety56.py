"""Supplementary pre-registered pure intervention contrast, excluded from model selection."""
from allocation56 import *
def risk_only():
    p=cases(SURVEYS)
    used={z for rows in design().values()for z,_ in rows}|{t['seed']for t in trials('pilot')}
    selected=[]
    for key in ('18(Clone)','34(Clone)'):
        selected.extend([(z,key)for z in p[key]if z not in used][:3])
    assert len(selected)==6
    return plan(selected,'AC',568260)
def seal():
    register('safety',risk_only(),dict(stage='Fresh seeds of the two known risk families. Fixed A vs C. Not part of candidate selection; all twelve count.',
           priority='Require no extra deaths, no loss of exits, and lower actual HP loss, check for conversion to timeout and other sources separately.'),[PKG/'safety56.py',PKG/'score56.py'])
if __name__=='__main__':seal()
