"""Conservative room-to-exit evidence from actual movements and actions.

Do not filter away stalled rooms. A real exit interaction requires a known
object in focus and a verified button. The next room is a separate outcome.
"""
import argparse,bisect,csv,gzip,hashlib,json,math,struct
from collections import defaultdict
from itertools import groupby
from pathlib import Path
from terrain_split import fingerprint

def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()

def command(raw,t):
    return struct.unpack_from('<I',raw,4*t)[0]

def gates(s):
    for i,k in enumerate(s['objectIds']):
        if s['objects'][6*i+5]:
            yield k,(s['x']+s['objects'][6*i],s['y']+s['objects'][6*i+1])

def gate_evidence(state,buttons,actual):
    t=state['frame'];key=command(buttons,t);focus=state['interacting']
    if not focus or not key&2048:return None
    objects=[(i,pos)for i,pos in gates(state)if i==focus]
    if len(objects)!=1:return None
    before=actual.get(t);after=actual.get(t+1)
    logged=before is not None and int(before['mask'])==key
    confirmed=bool(logged and after is not None and int(after['sampled'])==262143 and int(after['held'])==key)
    return dict(t=t,focus=focus,role=state['why'],pos=objects[0][1],logged=logged,confirmed=confirmed)

def metric(folder):
    with gzip.open(folder/'states.jsonl.gz','rb')as f:states=list(map(json.loads,f))
    with (folder/'steering.tsv').open(encoding='utf8')as f:trace={int(x['tick']):x for x in csv.DictReader(f,delimiter='\t')}
    tape=(folder/'actions.bin').read_bytes()
    episode=json.loads((folder/'episode.json').read_bytes())
    assert len(tape)==episode['end']['frame']*4
    layouts=defaultdict(list)
    with (folder/'graph.tsv').open(encoding='utf8')as stream:
        for row in csv.DictReader(stream,delimiter='\t'):
            if row['kind']=='ground':
                layouts[(int(row['room']),int(row['version']))].append((float(row['left']),float(row['right']),float(row['y']),int(row['flags'])))
    stamps=[json.loads(q)for q in (folder/'progress.jsonl').read_bytes().splitlines()]
    ticks=[p['frame']for p in stamps]
    def when(t):
        j=bisect.bisect_left(ticks,t)
        if j>=len(ticks):return None
        if ticks[j]==t:return [stamps[j]['activeSeconds']]*2
        if j==0:return None
        return [stamps[j-1]['activeSeconds'],stamps[j]['activeSeconds']]
    groups=[(key,list(seq))for key,seq in groupby(states,key=lambda z:z['room'])]
    counts=[];prev=0
    for index,(room,series)in enumerate(groups):
        assert room>prev;prev=room
        opening=series[0];start=opening['frame'];nxt=groups[index+1][1][0]if index+1<len(groups)else None
        available=[s for s in series if list(gates(s))]
        evidence=[r for z in available if (r:=gate_evidence(z,tape,trace)) is not None]
        click=evidence[-1]if evidence else None
        end=click["t"]if click else (nxt['frame']-1 if nxt else len(tape)//4-1)
        # Use the last continuous cleared observation run before gate use.
        ready=None
        for s in series:
            if s['frame']>end:break
            if s['blocked']or s['dialogue']:continue
            if not s['cleared']:ready=None
            elif ready is None and list(gates(s)):ready=s['frame']
        room_trace=[r for t,r in trace.items()if start<=t<=end and int(r['room'])==room]
        key=next(((room,int(z['version']))for z in reversed(room_trace)if (room,int(z['version']))in layouts and z['requested']=='1'),None)
        done=bool(click and click['confirmed']and nxt)
        counts.append(dict(room=room,entered=start,entry_time=when(start),chapter=opening['chapter'],map=opening['map'],
             role=opening['skull'],other=opening['nextSkull'],next_room=nxt['frame'] if nxt else None,
             actual_inputs=end-start+1,gate_seen=bool(available),gate_actions=evidence,
             last_clear=ready,after_clear=end-ready if ready is not None and done else None,
             confirmed_transition=done,shape=fingerprint(layouts[key]) if key else None,
             terrain_samples=len(room_trace),taken=series[-1]['taken']-opening['taken'],
             kills=series[-1]['kills']-opening['kills'],room_span=(nxt['frame'] if nxt else len(tape)//4)-start))
    total=sum(z['room_span']for z in counts)
    if total!=len(tape)//4:raise ValueError("incomplete room intervals")
    result=dict(tag=folder.parent.name,rooms=counts,controls=total,ending=episode['status'],source=digest(folder.parent/'opening.dat'),
                seed=states[0]['seed'],evidence={p:digest(folder/p)for p in ('states.jsonl.gz','steering.tsv','graph.tsv','actions.bin','progress.jsonl','episode.json')})
    return result

def comparisons(left,right):
    if left['source']!=right['source']or left['seed']!=right['seed']:raise ValueError('starting condition')
    pairs=[]
    for a,b in zip(left['rooms'],right['rooms']):
        if a['room']!=b['room']or a['chapter']!=b['chapter']:break
        if not a['shape']or a['shape']!=b['shape']:continue
        item=dict(room=a['room'],both=bool(a['confirmed_transition']and b['confirmed_transition']),
                  shape=a['shape'],exit_times=None,post_clear=None,matching_gate=None)
        if item['both']:
            item['exit_times']=[a['actual_inputs'],b['actual_inputs']]
            ac=a['gate_actions'][-1]['pos'];bc=b['gate_actions'][-1]['pos']
            item['matching_gate']=math.dist(ac,bc)<.1
            if item['matching_gate']and a['after_clear']is not None and b['after_clear']is not None:
                item['post_clear']=[a['after_clear'],b['after_clear']]
        pairs.append(item)
    return pairs

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('out',type=Path)
    p.add_argument('labels',nargs='+')
    a=p.parse_args();data={};paired={}
    for tag in a.labels:
        x=metric(a.root/tag/'play-0001');data[tag]=x
        print(tag,len(x['rooms']),sum(v['confirmed_transition']for v in x['rooms']),
            sum(v['gate_seen']for v in x['rooms']),x['rooms'][-1]['room_span'])
    for key,x in data.items():
        for k,y in data.items():
            if k>key and x['source']==y['source']and x['seed']==y['seed']:paired[key+'~'+k]=comparisons(x,y)
    with a.out.open('x',encoding='utf8')as f:
        json.dump(dict(script=digest(Path(__file__)),runs=data,comparisons=paired,
            scope="From entry to focused input, with subsequent room recorded. No claim that the button alone caused the transition."),
            f,indent=1,sort_keys=True,allow_nan=False)
if __name__=='__main__':main()
