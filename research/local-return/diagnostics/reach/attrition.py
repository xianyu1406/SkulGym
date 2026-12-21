"""Finite paired accounting at a required milestone. Standard library only.
This is not a controlled direct effect; arriving at a milestone depends on the policy.
Each unit has two terminal observations under the two versions being contrasted.
"""
from collections import Counter,defaultdict
from itertools import product
from math import isclose
from coverage_core import require,ratio
def tally(pairs):
    """Input tuples ((reached,success),(reached,success)).
    A success must entail reaching this milestone. Pairs unobserved on either
    side cannot be used here; filter those explicitly before invoking tally.
    """
    c=Counter()
    for p,q in pairs:
        require(len(p)==len(q)==2 and all(type(t)is bool for t in (*p,*q)),'incomplete pair')
        require((not p[1]or p[0])and(not q[1]or q[0]),'not a required milestone')
        c['pairs']+=1
        for name,(seen,success)in (('left',p),('right',q)):
            c[name+'_reached']+=int(seen);c[name+'_success']+=int(success)
        k='both'if p[0]and q[0]else'left'if p[0]else'right'if q[0]else'neither'
        c['reach_'+k]+=1;c['net_'+k]+=int(p[1])-int(q[1])
        if k=='both':
            c['plus']+=int(p[1]and not q[1]);c['minus']+=int(q[1]and not p[1]);c['joint']+=int(q[1]and p[1])
    n=c['pairs']
    require(sum(c['reach_'+k]for k in ('both','left','right','neither'))==n,'reach membership')
    require(c['net_both']==c['plus']-c['minus']and c['net_neither']==0,'joint accounting')
    gap=c['left_success']-c['right_success']
    require(gap==c['net_both']+c['net_left']+c['net_right'],'attrition identity')
    keys='pairs reach_both reach_left reach_right reach_neither left_success right_success left_reached right_reached net_both net_left net_right plus minus joint'.split()
    z={k:c[k]for k in keys}
    for name in ('left','right'):
        z[name+'_rate']=ratio(c[name+'_success'],n)
        z[name+'_if_reached']=ratio(c[name+'_success'],c[name+'_reached'])
    z.update(gap=ratio(gap,n),difference=gap,paired_conditional=ratio(c['net_both'],c['reach_both']),
        common_contribution=ratio(c['net_both'],n),different_reach_contribution=ratio(c['net_left']+c['net_right'],n))
    a,b=z['left_if_reached'],z['right_if_reached'];z['separate_conditional']=None if a is None or b is None else a-b
    return z
def compare_stages(rows,left,right):
    data=defaultdict(dict);aliases={}
    for r in rows:
        arm=r['arm']
        if arm not in (left,right):continue
        u=r['unit']
        require(u and arm not in data[u]and aliases.setdefault(r['identity'],u)==u,'repeated arm or unit')
        data[u][arm]=r
    pairs=[]
    for u,m in data.items():
        if left not in m or right not in m:continue
        a,b=m[left],m[right]
        require(a['assigned']==b['assigned']and a['identity']==b['identity'] and a['stages'].keys()==b['stages'].keys(),'cannot pair')
        require(type(a['success'])is bool and type(b['success'])is bool,'incomplete episode')
        pairs.append((a,b))
    out={}
    stages=sorted({s for a,b in pairs for s in a['stages']})
    for name in stages:
        sample=[(a,b)for a,b in pairs if name in a['stages']]
        joined=[];killed=[];unknown=0
        for a,b in sample:
            v,w=a['stages'][name],b['stages'][name]
            if any(s['seen']is None or (s['seen']and s['completed']is None) for s in (v,w)):
                unknown+=1;continue
            require(all(s['seen'] or s['completed']is None for s in (v,w)),'unreached marked as failed')
            joined.append(((v['seen'],a['success']),(w['seen'],b['success'])))
            killed.append(((v['seen'],v['completed']is True),(w['seen'],w['completed']is True)))
        out[name]=dict(assigned=len(sample),unknown=unknown,target=tally(joined),milestone=tally(killed))
    return dict(paired=len(pairs),stages=out)
def tests():
    allowed=[(False,False),(True,True),(True,False)]
    pairs=list(product(allowed,repeat=2))
    for p,q in product(pairs,repeat=2):
        t=tally([p,q]);reverse=tally([(p[1],p[0]),(q[1],q[0])])
        assert t['gap']==-reverse['gap']and t['difference']==t['net_both']+t['net_left']+t['net_right']
    for pair in [[((False,True),(True,True))],[((None,False),(False,False))]]:
        try:tally(pair)
        except ValueError:continue
        raise AssertionError('impossible outcome accepted')
    # Separate conditional success looks worse even though the left wins more overall.
    left_better=tally([((True,True),(True,True)),((True,True),(False,False)),((True,False),(False,False))])
    assert left_better['gap']>0 and left_better['separate_conditional']<0 and left_better['paired_conditional']==0
    assert tally([])['gap']is None
    print('PASS 81 outcome patterns, reversal, missing stage and conserved net outcome difference')
if __name__=='__main__':tests()
