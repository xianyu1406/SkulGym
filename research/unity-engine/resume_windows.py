"""Distinguish a change observed in a coroutine from an unbracketed phase change."""
from collections import Counter,defaultdict
def check(x,why):
    if not x:raise ValueError(why)
def counters(marks,events,observed,total):
    lookup=defaultdict(list);count=Counter(net_inside=0,missed_net=0);active=set()
    for x in events:
        group=lookup[x['tick']]
        check(x['order']==len(group) and x['gap']in (0,1) and x['tick']in range(total),'timeline')
        if x['gap']:
            check(not x['depth'] and not x['leaf']and not x['root']and x['outer']==x['inner']==-1,'outside task')
        else:
            check(x['depth']>=1 and x['leaf']and x['root']and 0<=x['outer']<=x['inner'],'observed scope')
        group.append(x)
    check(len(marks)==total and all(j==x['tick']for j,x in enumerate(marks)),'periods')
    for r in marks:
        j=r['tick'];g=lookup[j]
        check(r['net']in (0,1)and r['gaps']==sum(e['gap']for e in g)and r['observed']+r['gaps']==len(g)and
          all(x['inner']<r['invocations']for x in g)and r['invocations']>=0,'coverage')
        if r['net']:
            active.add(j)
            if r['observed'] and not r['gaps']:count['net_inside']+=1
            if not g:count['missed_net']+=1
        for k in ('invocations','gaps','drops','net','observed'):count[k]+=r[k]
        count['errors']=max(r['errors'],count['errors'])
    return dict(**count,disagreement=len(active^set(observed)),
       valid=bool(active==set(observed)and not count['errors']and not count['drops']and
            not count['missed_net']and count['invocations']))
def classify(phase,left,right):
    stage='Update/ScriptRunDelayedDynamicFrameRate'
    def brief(group):
        return [dict(root=g['root'],leaf=g['leaf'],depth=g['depth'])for g in group if not g['gap']]
    if phase['first_recorded_change']is None:return dict(kind='none')
    if stage not in phase['phase_labels']:return dict(kind='different phase')
    if any(v not in (stage,'no further change')for v in phase['phase_labels']):return dict(kind='mixed')
    if not(left or right)or any(g['gap']for g in left+right):return dict(kind='incomplete',left=brief(left),right=brief(right))
    for label,side in zip(phase['phase_labels'],(left,right)):
        if label==stage and not side:return dict(kind='incomplete',left=brief(left),right=brief(right))
    return dict(kind='covered change',left=brief(left),right=brief(right))
