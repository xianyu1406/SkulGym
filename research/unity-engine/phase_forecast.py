"""Independent calculation for a measured native short workload.
Keep external volatility separate from all unobserved loading clients.
"""
import math
from collections import Counter
def require(v,m):
    if not v:raise ValueError(m)
def up(n):
    require(math.isfinite(n)and n>0,'amount')
    return 64*math.ceil(n/64)
def bound(groups,concurrent):
    ids=set();widths=Counter();active=[];titles=[];remainders=[]
    require(type(concurrent)is int and concurrent in (1,3),'launch shape')
    require(len(groups)>=12,'cold batches')
    scope=None
    for group in groups:
        key=group['identity'];n=group['width']
        if scope is None:scope=group['workload']
        require(group['workload']==scope and group['depth']==concurrent and key not in ids and group['matched'],'identity')
        ids.add(key);widths[n]+=1
        require(3<=n<=7 and n==len(group['lanes'])and 0<group['longest_sample_s']<=1 and group['page_change']==0
            and not group['warnings'],'coverage')
        for player in group['lanes']:
            t=player['title'];p=player['peak']
            require(player['identity']not in ids and 0<t<=player['title_peak']<=p and p>t and
               math.isfinite(p)and player['complete'],'measurement')
            ids.add(player['identity']);titles.append(t);active.append(p);remainders.append(p-t)
    require(all(widths[w]>=2 for w in range(3,8))and len(active)>=60,'width coverage')
    h=max(active);entrance=up(max(titles));tail=up(1.5*max(remainders)+64)
    old=up(h*1.20+128);now=up(max(1.25*h,h+192,entrance+tail))
    require(now<=old and now-64<=old-96,'no relaxed early retirement')
    extra=2752+max(256,concurrent*(old-now))
    require(entrance+tail<=now and now-64>=h+128,'reserve')
    return dict(batches=len(groups),clients=len(active),widths={str(k):v for k,v in sorted(widths.items())},
          max_peak=h,max_ready=max(titles),max_growth=max(remainders),ready=entrance,tail=tail,
          instance=now,ceiling=now-64,old=old,depth=concurrent,supplement=extra)
def headroom(forecast,n,available,free,limit):
    require(type(n)is int and 1<=n<=8 and 0<available<=limit and free>0,'resource snapshot')
    s=forecast;expected=s['instance']*n+s['supplement']
    require(s['supplement']>=2752+max(256,s['depth']*(s['old']-s['instance'])),'title exposure')
    base=max(4352,math.ceil(limit*.09))
    return dict(predicted=expected,commit_margin=available-base-expected,physical_margin=free-6144-expected,
        required_commit=base+expected,required_memory=6144+expected)
def check_actual(forecast,batches):
    """Retrospective coverage, never a substitute for new-process safety checks."""
    minimum=math.inf;limit=math.inf;failed=0
    for b in batches:
        q=headroom(forecast,b['width'],**b['initial'])
        minimum=min(minimum,q['commit_margin'],q['physical_margin'])
        for item in b['lanes']:
            limit=min(limit,forecast['ready']-item['title'],forecast['ceiling']-item['peak'],
                forecast['tail']-(item['peak']-item['title']))
        failed+=int(not b['matched']or b['page_change']or b['warnings']or
             q['commit_margin']<0 or q['physical_margin']<0 or b['minimum_commit']<max(4352,math.ceil(b['initial']['limit']*.09))+2752
             or b['minimum_physical']<6144+2752 or b['minimum_gpu']<1536 or b['minimum_os']<12288)
    require(math.isfinite(minimum)and math.isfinite(limit),'no records')
    return dict(minimum_admission=minimum,minimum_measured_slack=round(limit,5),rejected=failed,
        supported=bool(not failed and limit>0 and minimum>=0))
