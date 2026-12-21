"""Support and opportunity accounting for sequential tasks. Standard library.
Do not use post-decision membership to define a causal treatment subgroup.
"""
from collections import Counter,defaultdict
from statistics import mean,median
from math import isfinite
def require(q,x):
    if not q:raise ValueError(x)
def classify(value,reference):
    if value is None:return 'unknown'
    return 'documented' if value in reference else 'outside'
def composition(parts,observed):
    """Unordered multisets with explicit constituents, no substring matches."""
    if parts is None:return 'unknown'
    if not parts or not all(type(x)is str and x.strip()for x in parts):raise ValueError('item identity')
    if len(parts)==1:return 'single'
    combos={tuple(sorted(x))for x in observed}
    if tuple(sorted(parts))in combos:return 'documented'
    elements={i for row in combos for i in row}
    return 'new_combination'if all(k in elements for k in parts)else'new_constituent'
def ratio(a,b):return a/b if b else None
def success(group):
    outcome=[r['success']for r in group if type(r['success'])is bool]
    require(all(r['success']is None or type(r['success'])is bool for r in group),'success type')
    return dict(assigned=len(group),terminal=len(outcome),wins=sum(outcome),
        missing=len(group)-len(outcome),rate=ratio(sum(outcome),len(outcome)))
def opportunity(group,stage):
    """Known exposure without a verified resolution stays distinct from a miss."""
    counts=Counter();cost=[]
    for r in group:
        if stage not in r['stages']:continue
        q=r['stages'][stage]
        counts['assigned']+=1
        for k in ('seen','target','completed'):require(q[k]is None or type(q[k])is bool,'stage marker')
        seen=q['seen'];done=q['completed']
        if done is True:require(seen is True,'completion without confirmed exposure')
        if q['target']is True:require(seen is True,'target without exposure')
        if seen is None:
            require(done is None,'uncertain exposure must be censored')
            counts['unknown_exposure']+=1;continue
        if not seen:
            require(done is None,'unreached stage scored as failure')
            counts['not_observed']+=1;continue
        counts['reached']+=1
        if q['target']is True:counts['target_seen']+=1
        if done is None:counts['pending']+=1
        else:counts['resolved']+=1;counts['achieved']+=int(done)
        if q.get('cost')is not None:
            require(isfinite(q['cost'])and q['cost']>=0,'stage cost')
            cost.append(q['cost'])
    require(counts['reached']==counts['pending']+counts['resolved'],'stage flow')
    out={k:counts[k]for k in ('assigned','reached','target_seen','resolved','achieved','not_observed','unknown_exposure','pending')}
    out.update(reach_rate=ratio(counts['reached'],counts['assigned']-counts['unknown_exposure']),
               conditional_rate=ratio(counts['achieved'],counts['resolved']),
               verified_fraction=ratio(counts['achieved'],counts['assigned']),cost_n=len(cost),median_cost=median(cost)if cost else None)
    return out
def paired(rows,left,right,field=None):
    by={};seen={}
    for r in rows:
        u=r['unit'];k=r['arm']
        require(k not in by.setdefault(u,{}),'duplicate observation')
        require(seen.setdefault(r['identity'],u)==u,'duplicate condition')
        by[u][k]=r
    comparisons=defaultdict(list)
    for unit,arms in sorted(by.items()):
        if not(left in arms and right in arms):continue
        a,b=arms[left],arms[right]
        require(a['identity']==b['identity']and a['assigned']==b['assigned'],'unmatched starting state')
        if a['success']is None or b['success']is None:continue
        require(type(a['success'])is bool and type(b['success'])is bool,'goal signal')
        label='all'if field is None else a['assigned'][field]
        comparisons[label].append((int(a['success']),int(b['success'])))
    return {k:dict(n=len(p),left=sum(i for i,j in p),right=sum(j for i,j in p),
               plus=sum(i>j for i,j in p),minus=sum(i<j for i,j in p),
               difference=mean(i-j for i,j in p))for k,p in comparisons.items()}
def analyze(rows,left,right,dimensions):
    require(all(r['unit']and r['identity']and r['arm']and set(r['assigned'])==set(dimensions)for r in rows),'dimension membership')
    result={'n':len(rows),'conditions':len({r['unit']for r in rows}),'paired':{'all':paired(rows,left,right)},'groups':{}}
    for k in dimensions:result['paired'][k]=paired(rows,left,right,k)
    arms=defaultdict(list)
    for e in rows:arms[e['arm']].append(e)
    for label,members in sorted(arms.items()):
        fields={}
        for section in ('assigned','realized'):
            fields[section]={}
            for k in sorted(set().union(*(e[section].keys()for e in members))):
                groups=defaultdict(list)
                for item in members:groups[item[section].get(k,'unknown')].append(item)
                fields[section][k]={name:success(z)for name,z in sorted(groups.items())}
        result['groups'][label]=dict(total=success(members),**fields,opportunities={k:opportunity(members,k)for k in sorted(set().union(*(e['stages'].keys()for e in members)))})
    return result
def tests():
    support=[['u','v'],['w','x'],['z']]
    assert composition(['v','u'],support)=='documented'
    assert composition(['v','x'],support)=='new_combination'
    assert composition(['u','u'],support)=='new_combination'
    assert composition(['r','t'],support)=='new_constituent'
    assert composition(['w'],support)=='single'and composition(None,support)=='unknown'
    one=dict(unit='a',identity='1',arm='l',success=True,assigned={'difficulty':'high'},realized={'gear':'new'},stages={'end':dict(seen=True,target=True,completed=True)})
    two=dict(one,arm='r',success=False,realized={'gear':'old'},stages={'end':dict(seen=False,target=False,completed=None)})
    three=dict(one,unit='b',identity='2',success=None,stages={'end':dict(seen=True,target=False,completed=None)})
    pending=dict(two,unit='c',identity='3',success=None,stages={'end':dict(seen=None,target=None,completed=None)})
    s=opportunity([one,two,three,pending],'end')
    assert s['assigned']==4 and s['resolved']==1 and s['conditional_rate']==1 and s['verified_fraction']==.25
    assert s['unknown_exposure']==1 and s['pending']==1 and s['not_observed']==1
    assert opportunity([two],'end')['conditional_rate']is None
    result=analyze([one,two,three,pending],'l','r',['difficulty'])
    assert result['paired']['difficulty']['high']['difference']==1 and result['paired']['all']['all']['n']==1
    for items in ([one,one],[one,dict(two,identity='2')],[one,dict(two,assigned={'difficulty':'normal'})],
                  [one,dict(two,unit='another')],[dict(two,stages={'end':dict(seen=False,target=False,completed=False)})]):
        try:analyze(items,'l','r',['difficulty'])
        except ValueError:continue
        raise AssertionError('invalid record accepted')
    print('PASS conditional opportunity, pending, unseen constituents, duplicate and unpaired worlds')
if __name__=='__main__':tests()
