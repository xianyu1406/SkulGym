"""Confirm same-frame and queued controller responses using already recorded game output."""
from action_lineage import read_one
from pathlib import Path
from collections import Counter,defaultdict
import csv,json
def read(p):return json.loads(p.read_bytes())
def require(test,msg):
    if not test:raise ValueError(msg)
def replay(root):
    data=read(root/'动作标记.json');constants=read(root/'回读汇总.json')
    table=defaultdict(Counter);outcomes={};claims={}
    for name,marks in data.items():
        q=read_one(root/'cases'/(name+'.zip'),marks)
        require(constants['digests'][name]==q['trace'],'wrong source '+name)
        for k,v in q['summary'].items():table[k].update(v)
        for item in q['rows']:
            key=(name,item['role'],item['proposal'])
            require(key not in claims,'duplicate claim')
            claims[key]=dict(cell=name,**item)
    require(dict(table)==constants['totals']and len(data)==9,'totals')
    with (root/'逐项核对.csv').open(encoding='utf-8-sig',newline='')as fp:
        lines=list(csv.DictReader(fp))
        for v in lines:
            key=(v['cell'],v['role'],int(v['proposal']))
            before=claims.pop(key)
            if 'sent' not in before:
                require(before['dispatch'] is None and v['sent']=='','missing dispatch must be an empty CSV value')
                before['sent']=None
            require({k:str(t)if t is not None else''for k,t in before.items()}==v,'verification of '+str(key))
    require(not claims,'missing observations')
    print('PASS',len(lines),'proposals verified from masks, timestamps, state transitions and intermediate markers')
    for k,q in table.items():print(k,'issued',q['matched'],'observed',q['observed'],'transition',q['confirmed'])
if __name__=='__main__':replay(Path(__file__).resolve().parent)
