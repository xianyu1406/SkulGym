"""Offline finite schedule bounds: no runtime uses a future duration.

Durations are a replay of work already measured. An idealized lower bound
on makespan is not a forecast of performance on a changed workload.
"""
import heapq
import math
from pathlib import Path
import sys
from engine_run import envroot,must,read,save,sha,slug

def occupation(rows,w):
    events=[]
    for r in rows:
        a,b=r['start'],r['end']
        must(0<=a<b and math.isclose(r['elapsed'],b-a,abs_tol=.01),'times')
        events.extend([(a,1),(b,-1)])
    events.sort();secs=[0.]*(w+1);active=0;last=events[0][0]
    for t,d in events:
        secs[active]+=t-last;last=t;active+=d
        must(0<=active<=w,'width')
    must(not active and math.isclose(sum(n*x for n,x in enumerate(secs)),sum(r['end']-r['start']for r in rows),abs_tol=1.e-5),'integral')
    return secs

def fifo(jobs,width):
    lanes=[(0.,i) for i in range(width)]
    for x in jobs:
        t,i=heapq.heappop(lanes)
        heapq.heappush(lanes,(t+x,i))
    return max(t for t,i in lanes)
def exact_minimum(jobs,width):
    if not jobs or width<1 or len(jobs)>12 or any(z<=0 or not math.isfinite(z)for z in jobs):raise ValueError('limit')
    desc=sorted(jobs,reverse=True)
    best=fifo(desc,width);floor=max(max(desc),math.fsum(desc)/width)
    free=[0.]*width
    def visit(j):
        nonlocal best
        if j==len(desc):
            best=min(best,max(free));return
        if best<=floor+1.e-10:return
        tested=set()
        for i in sorted(range(width),key=free.__getitem__):
            t=free[i]
            if t in tested or t+desc[j]>=best:continue
            tested.add(t);free[i]=t+desc[j];visit(j+1);free[i]=t
    visit(0)
    return best

def scenario(q):
    w=q['width'];rows=q['lanes'];duration=[r['end']-r['start']for r in rows]
    must(1<=w<=4 and len(rows)==w,'single batch')
    occ=occupation(rows,w);span=sum(occ);work=math.fsum(duration)
    must(math.isclose(span,q['summary']['active'],abs_tol=.01),'span')
    floor=work/w
    repeated=[]
    for rounds in (2,3):
        jobs=duration*rounds
        barrier=sum(max(jobs[i:i+w])for i in range(0,len(jobs),w))
        ideal=exact_minimum(jobs,w)
        reversed_order=duration[::-1]*rounds
        actual=fifo(jobs,w)
        must(ideal<=actual+.0001 and actual<=barrier+.0001,'bound')
        repeated.append(dict(rounds=rounds,barrier=barrier,optimal=ideal,ordered=actual,reversed=fifo(reversed_order,w),
                 extra_if_held=(q['wall']-span)*rounds))
    return dict(width=w,active=span,wall=q['wall'],occupancy=occ,mean=work/span,
                capacity_loss=w*span-work,lane_seconds=work,balanced_floor=floor,non_active=q['wall']-span,
                continuous_ceiling=q['wall']/(q['wall']-span+floor),repeated=repeated)
def run(name,labels):
    e=envroot('SKUL_EVIDENCE');out=e/'核验'/(slug(name)+'_vacancy.json')
    rows={}
    for k in labels:
        p=e/'核验'/(slug(k)+'_rooms.json');q=read(p)
        must(q['qualified']and q['summary']['all_confirmed']and k not in rows,'evidence')
        data=scenario(q)
        rows[k]=dict(source=sha(p),case=q['case'],controls=sum(t['n']for t in q['lanes']),**data)
        print(k,round(data['mean'],3),round(data['capacity_loss'],2),
              [[round(b[x],1)for x in ('barrier','optimal','ordered','reversed')]for b in data['repeated']])
    record=dict(code=sha(Path(__file__)),rows=rows,scope='Offline, fixed service durations copied two or three times. Full real episodes remain indivisible. Start gaps dropped in repeated examples. Cannot predict actual scheduling gains.')
    if out.exists():must(read(out)==record,'check')
    else:save(out,record)
if __name__=='__main__':run(sys.argv[1],sys.argv[2:])
