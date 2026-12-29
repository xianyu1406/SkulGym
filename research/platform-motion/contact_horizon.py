"""Reconstruct target availability and first credited hits using ordered in-game observations."""
from __future__ import annotations
from collections import defaultdict, deque, Counter
import heapq
import math
import statistics
import struct
from air_handover import read_table, digest, FULL

SPAN=120
DEFAULT=5/60


def check(ok,why):
    if not ok: raise ValueError(why)


class Paths:
    """Distances indexed by landing coordinate as well as support."""
    def __init__(self,first):
        self.first=first
        self.surfaces={}
        self.edges=defaultdict(list)
    def add(self,a,b,x,y,price):
        check(math.isfinite(price) and price>=0 and math.isfinite(x) and math.isfinite(y),"edge")
        self.edges[a].append((b,x,y,price))
    def expand(self,source,x,speed):
        check(speed>0 and source in self.surfaces,"start")
        def shortest():
            best={(source,x):0.}
            waiting=[(0.,source,x)]
            while waiting:
                initial,k,pos=heapq.heappop(waiting)
                if initial!=best[k,pos]: continue
                yield k,pos,initial
                for dest,launch,landing,price in self.edges[k]:
                    cost=initial+abs(pos-launch)/speed+price
                    if cost<best.get((dest,landing),math.inf):
                        best[dest,landing]=cost
                        heapq.heappush(waiting,(cost,dest,landing))
        labels=defaultdict(list)
        for k,where,age in shortest():
            labels[k].append((where,age))
        return labels


def scene(path):
    result={}
    for line in read_table(path):
        k=int(line['room']),int(line['version'])
        if k not in result: result[k]=Paths(int(line['tick']))
        s=result[k]
        check(s.first==int(line['tick']),"heterogeneous timestamps")
        i=int(line['id'])
        if line['kind']=='ground':
            check(i not in s.surfaces,"duplicate deck")
            s.surfaces[i]=int(line['flags'])
        elif line['kind']=='move':
            s.add(i,int(line['target']),float(line['left']),float(line['right']),
                   60*(float(line['seconds'])+float(line['penalty'])))
    for s in result.values():
        check(all(k in s.surfaces and all(z[0] in s.surfaces for z in links)
              for k,links in s.edges.items()),"missing deck")
    return result


def speeds(path):
    history=defaultdict(lambda:deque(maxlen=19))
    old=None
    for q in read_table(path):
        t=int(q['tick'])
        if old and t==int(old['tick'])+1 and all(q[k]==old[k] for k in ('head','room','version')):
            if (q['ground']==old['ground']=='1' and q['actorReady']==old['actorReady']=='1'
                and q['inputLock']==old['inputLock']=='0' and old['mask'] in ('1','2')
                and q['held']==old['mask'] and int(q['sampled'])==FULL and not q['action'] and not old['action']):
                dx=(float(q['x'])-float(old['x']))*(1 if old['mask']=='2' else -1)
                if 2.25/60<dx<10.5/60: history[q['head']].append(dx)
        values=history[q['head']]
        yield t,(statistics.median(values) if len(values)>=3 else DEFAULT)
        old=q


def ranks(rows,chosen,graph,tick,speed):
    """Do not use future contacts or action labels to construct an alternative."""
    current=next(i for i,r in enumerate(rows) if int(r['actor'])==chosen)
    origin=int(rows[0]['from'])
    check(all(z['from']==rows[0]['from']and z['px']==rows[0]['px'] for z in rows),"position")
    ready=graph and graph.first<=tick and origin in graph.surfaces
    positions=graph.expand(origin,float(rows[0]['px']),speed) if ready else {}
    candidates=[]
    for row in rows:
        dx,dy=float(row['gapX']),float(row['gapY'])
        point=float(row['x'])
        near=dx+2.35*dy
        dst=int(row['to'])
        width=max(0.,abs(point-float(row['px']))-dx)
        hidden=float(row['hidden'])!=0
        if ready and dst in positions:
            contact=min(cost+max(0.,abs(x-point)-width)/speed for x,cost in positions[dst])
            if dst==origin:contact=near/speed
        else:contact=None
        candidates.append(dict(token=int(row['actor']),gap_x=dx,gap_y=dy,distance=near,
                                initial=float(row['value']),hidden=hidden,seconds=None if contact is None else contact/60,
                                dest=dst,keep=row['last']==row['actor'],hp=float(row['hp'])))
    # For the geometry-only estimators, unavailable comparisons fall back as
    # a whole. The current decision wins exact ties, never a process-local ID.
    def choose(values):
        best=min(values)
        if values[current]==best:return current
        ids=[j for j,v in enumerate(values)if v==best]
        return ids[0] if len(ids)==1 else current
    covering=all(v['seconds'] is not None for v in candidates)
    body=choose([v['distance']+7*int(v['hidden'])for v in candidates])
    graph_only=choose([v['seconds']*60*speed+7*int(v['hidden'])for v in candidates])if covering else current
    adjusted=choose([v['initial']-v['distance']+v['seconds']*60*speed for v in candidates]) if covering else current
    return dict(scores=candidates,source=origin,speed=speed,covered=covering,
                pick=dict(recorded=current,distance=body,terrain=graph_only,adjusted=adjusted))


def outcome(states,events,t,candidates,horizon=SPAN):
    eligible={v['token'] for v in candidates}
    a=states[t];hit=selected=turn=None
    victims=[];damage=0.;hit_by=0;age=0;status='complete'
    for i in range(1,horizon+1):
        if t+i>=len(states):status='end';break
        v=states[t+i];p=states[t+i-1]
        if v['room']!=a['room']:status='changed';break
        if not v['valid'] or v['sampled']!=FULL or v['held']!=p['mask']:
            status='missing';break
        age=i
        batch=events.get(t+i-1,[])
        observed={k for k,_ in batch if k in eligible}
        if hit is None and observed:
            hit=i;victims=sorted(observed)
        if selected is None and a['actor'] in observed:selected=i
        if turn is None and v['fought'] and v['actor']!=a['actor']:turn=i
        damage+=sum(x for _,x in batch)
        hit_by=v['taken']-a['taken']
    return dict(age=age,status=status,time=hit,selected=selected,victims=victims,output=damage,
                incoming=hit_by,other_focus=turn,dead=bool(states[t+age]['hp']<=0))


def data(folder):
    tapefile=folder/'actions.bin'
    tape=[x[0]for x in struct.iter_unpack('<I',tapefile.read_bytes())]
    states=[]
    for t,line in enumerate(read_table(folder/'outcomes.tsv')):
        check(t==int(line['tick'])and int(line['mask'])==tape[t],"tape")
        row={k:int(line[k])for k in ('room','version','mask','held','sampled','valid','fought','actor','choices','choice','ground')}
        row.update({k:float(line[k])for k in ('taken','hp','shield')})
        states.append(row)
    check(len(tape)==len(states),"length")
    hits=defaultdict(list)
    for e in read_table(folder/'impacts.tsv'):
        i=int(e['tick'])
        if i<0:continue
        check(states[i]['room']==int(e['room'])and states[i]['mask']==int(e['key']),"impact")
        hits[i].append((int(e['victim']),float(e['amount'])))
    return states,hits


def collect(folder,interval=30):
    states,events=data(folder)
    graph=scene(folder/'graph.tsv')
    speeds_at={t:x for t,x in speeds(folder/'steering.tsv') if t%interval==0}
    groups=defaultdict(list)
    for r in read_table(folder/'focus-scores.tsv'):
        t=int(r['tick'])
        if t%interval==0: groups[t].append(r)
    counts=Counter()
    examples=[]
    for t in range(0,len(states),interval):
        a=states[t];q=groups[t]
        if not a['valid'] or not a['fought'] or len(q)<2:
            counts['not_a_multiple_choice']+=1;continue
        check(len(q)==a['choices']and len(set(row['actor']for row in q))==len(q),"candidates")
        if not t or a['held']!=states[t-1]['mask'] or a['sampled']!=FULL:
            counts['unconfirmed_input']+=1;continue
        if a['actor']!=a['choice'] or not any(int(i['actor'])==a['actor']for i in q):
            counts['another_layer']+=1;continue
        graph_at=graph.get((a['room'],a['version']))
        item=ranks(q,a['actor'],graph_at,t,speeds_at.get(t,DEFAULT))
        result=outcome(states,events,t,item['scores'])
        examples.append(dict(t=t,room=a['room'],version=a['version'],ground=a['ground'],
              measured_speed=t in speeds_at,**item,future=result))
    counts['included']=len(examples)
    check(sum(counts.values())==len(range(0,len(states),interval)),"samples")
    return dict(counts=dict(counts),examples=examples,
       files={name:digest(folder/name)for name in ('steering.tsv','actions.bin','outcomes.tsv','graph.tsv','impacts.tsv','focus-scores.tsv')})


def summarize(rows):
    observed=[v for v in rows if v['future']['time'] is not None]
    single=[v for v in observed if len(v['future']['victims'])==1]
    completed=[v for v in rows if v['future']['status']=='complete']
    counts={}
    for key in ('recorded','distance','terrain','adjusted'):
        def hit(r,k):return r['scores'][r['pick'][k]]['token'] in r['future']['victims']
        counts[key]=dict(correct=sum(hit(r,key)for r in single),
              changed=sum(r['pick'][key]!=r['pick']['recorded']for r in rows),
              gained=sum(hit(r,key)and not hit(r,'recorded')for r in single),
              lost=sum(hit(r,'recorded')and not hit(r,key)for r in single))
    return dict(n=len(rows),covered=sum(x['covered']for x in rows),single=len(single),multi=len(observed)-len(single),
       no_hit=sum(v['future']['time']is None for v in completed),
       unresolved=sum(v['future']['status']!='complete' and v['future']['time']is None for v in rows),
       full=len(completed),incoming=sum(v['future']['incoming']>0 for v in completed),
       hits_on_actor=sum(v['future']['selected']is not None for v in completed),models=counts)
