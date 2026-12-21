"""Independent finite-cohort reconciliation. Does not require sibling modules."""
import json,sys,hashlib,math
from pathlib import Path
from collections import Counter,defaultdict
def require(c,s):
    if not c:raise ValueError(s)
def audit(d):
    doc=lambda f:json.loads((d/f).read_bytes())
    sha=lambda f:hashlib.sha256((d/f).read_bytes()).hexdigest()
    sources=doc('traces.json');ref=doc('reference.json');meta=doc('成本.json')
    require(meta['reference']==sha('reference.json')and meta['observed']==sha('traces.json'),'coverage files')
    require(len({q['trace']for q in sources})==len(sources)==195,'history')
    for k,view in ref.items():
        v=[p for p in sources if k=='all'or p['fit']]
        require(len(v)==view['n']and {tuple(p['traits'])for p in v}=={tuple(row)for row in view['traits']},'talents')
        for label in ('pairs','signal','bosses'):
            require(sorted(set().union(*(p[label].keys()for p in v)))==view[label],label)
        require({a['difficulty']for a in v}==set(view['levels']),'levels')
    obs=doc('cohort.json');out=doc('coverage.json')['all']
    records=defaultdict(dict)
    for a in obs['rows']:
        require(a['arm']not in records[a['unit']],'repeated condition')
        records[a['unit']][a['arm']]=a
    require(len(records)==100 and all(len(a)==4 for a in records.values()),'counts')
    for idx in range(1,6):
        matrix=Counter()
        for g in records.values():
            def level(q):
                stage=q['stages'][str(idx)]
                return 0 if not stage['seen']else 2 if stage['completed']else 1
            matrix[level(g['full']),level(g['no-neural'])]+=1
        s=out['stages']['stages'][str(idx)]['milestone']
        require(matrix[1,2]==s['minus']and matrix[2,1]==s['plus']and matrix[2,2]==s['joint'],'common stage wins')
        require(matrix[0,2]==-s['net_right']and matrix[2,0]==s['net_left']and matrix[0,0]==s['reach_neither'],'missing reach')
        require(matrix[2,1]-matrix[1,2]+matrix[2,0]-matrix[0,2]==s['difference'],'net')
    q=out['stages']['stages']['4']['milestone']
    require(q['left_success']==33 and q['right_success']==35 and q['reach_both']==38 and
        math.isclose(q['separate_conditional'],33/44-35/48)and math.isclose(q['paired_conditional'],-2/38),'chapter 4')
    q=out['stages']['stages']['5']['target']
    require((q['reach_both'],q['net_both'],q['net_left'],q['net_right'],q['difference'])==(28,1,3,-6,-2),'chapter 5')
    print('PASS 195 historical records and both denominators in 400 trials via independent 3 x 3 tables')
if __name__=='__main__':audit(Path(__file__).resolve().parent)
