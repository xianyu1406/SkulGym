"""Replay the public fixed-budget accounting. Inputs are episode summaries only."""
import json,math,sys
from pathlib import Path
from review_eval import combined
from review_budget import tests
from continuation import tests as schedule_tests
def check(v,msg):
    if not v:raise ValueError(msg)
def run(d):
    tests();schedule_tests()
    raw=json.loads((d/'episode_counts.json').read_bytes())
    contracts=json.loads((d/'性能与界限.json').read_bytes())
    gate=json.loads((d/'timing.json').read_bytes())
    check(len(raw)==len(contracts)==len(gate)==6,'grid')
    for key,table in raw.items():
        check(len(table)==len({q['key']for q in table})==24,'units')
        check(combined(table)==contracts[key],'precommitted alarm counts')
        cap=contracts[key]['limits']
        check(cap['hits']==117 and cap['maximum']<=cap['available']<=cap['hits'],'nested support')
        for name,arm in gate[key]['arms'].items():
            check(arm['blocks']==cap['blocks']>=arm['count']>=arm['covered']and arm['covered']<=cap['maximum'],'fixed capacity')
            if name.startswith('fixed/'):
                original=contracts[key]['online'][name.split('/')[1]]
                check(original['covered']==arm['covered']and original['count']==arm['count'],'baseline')
        for arm,delta in [('original','gate_original'),('uniform','gate_uniform')]:
            gap=gate[key]['arms']['dynamic/'+arm]['covered']-gate[key]['arms']['fixed/'+arm]['covered']
            check(gap==gate[key]['events'][delta]['sum'],'change in matching')
    print('PASS 6 settings x 24 paired units, event ceilings, score schedules and differences')
if __name__=='__main__':run(Path(__file__).resolve().parent)
