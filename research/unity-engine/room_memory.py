"""Observed resource phases for original engine clients.

A phase name is the most recent state acknowledged by a caller, not the exact
instant a transition or allocation occurred. Prior process high-water is not
current committed memory. Never discount private bytes by shared disk size.
"""
from __future__ import annotations
from collections import defaultdict
import math,sys,json
from pathlib import Path
def verify(ok,reason):
    if not ok:raise ValueError(reason)
def point(label,budget):
    x=label.split('/')
    if len(x)==1:return dict(phase=x[0],room=-1,frame=-1)
    if len(x)!=3:raise ValueError('phase shape')
    chapter,n,f=x;n=int(n);f=int(f)
    verify(n>=0 and 0<=f<=budget,'phase')
    return dict(phase='after_last_ack'if f==budget else chapter or 'unknown',room=n,frame=f)
def budget(data,completed):
    """Data rows use the established private host watcher, including startup."""
    groups=defaultdict(list);last={};together=[];times=[];bad=0
    for host in data:
        clients=host['processes'];stats=[]
        for key,pc in clients.items():
            i=int(key)
            verify(1<=i<=len(completed),'unplanned process')
            index=point(pc['phase'],completed[i-1])
            vals=dict(index,private=pc['private'],rss=pc['rss'],high=pc['peak_private'],cpu=pc['cpu'])
            verify(all(math.isfinite(z)and z>=0 for z in (pc['private'],pc['rss'],pc['peak_private'],pc['cpu'])),'cost read')
            verify(pc['peak_private']>=pc['private']-.011,'peak')
            verify(i not in last or pc['pid']==last[i][0],'new process in same slot')
            if index['frame']>=0:
                verify(i not in last or index['frame']>=last[i][1],'nonmonotone')
            last[i]=(pc['pid'],max(index['frame'],last.get(i,(0,-1))[1]))
            groups[i].append(vals);stats.append(pc['private'])
        times.append(len(stats));together.append(sum(stats));bad+=int(bool(host['early']or host['pressure']))
    verify(set(groups)==set(range(1,len(completed)+1))and max(times)==len(completed),'all processes observed')
    records=[]
    for i,values in sorted(groups.items()):
        metrics=[]
        bounds=[0]+[j for j in range(1,len(values))if (values[j]['phase'],values[j]['room'])!=(values[j-1]['phase'],values[j-1]['room'])]+[len(values)]
        for left,right in zip(bounds,bounds[1:]):
            block=values[left:right];first=block[0];end=block[-1]
            metrics.append(dict(phase=first['phase'],room=first['room'],n=len(block),a=first['frame'],b=end['frame'],
              begin=first['private'],end=end['private'],low=min(q['private']for q in block),high=max(q['private']for q in block),
              resident=max(q['rss']for q in block),peak=max(q['high']for q in block)))
        records.append(dict(slot=i,frames=completed[i-1],phases=metrics))
    return dict(lanes=records,count=len(data),coincident=max(together),alarms=bad,all_busy=sum(t==len(completed)for t in times),
         minima={k:min(s[k]for s in data)for k in ('free','available','system_disk','gpu_free')},
         page_range=[min(x['page_total']for x in data),max(x['page_total']for x in data)])
def summarize(d):
    rows=[]
    for i,t in enumerate(d['lanes'],1):
        z=t['phases'];verify(t['slot']==i and z,'series')
        check=0
        for r in z:
            verify(0<=r['low']<=min(r['begin'],r['end'])and max(r['begin'],r['end'])<=r['high']<=r['peak']+.011 and r['n']>0,'bounds')
            if r['a']>=0:
                verify(check<=r['a']<=r['b']<=t['frames'],'acknowledgements');check=r['b']
        opening=[p for p in z if p['room']<0]
        closing=[p for p in z if p['b']==t['frames']]
        playing=[p for p in z if p['room']>=0 and p['b']<t['frames']]
        verify(all(p['phase']=='after_last_ack'and p['a']==t['frames']for p in closing),'terminal boundary')
        verify(opening and playing,'insufficient coverage')
        rows.append(dict(slot=i,frames=t['frames'],last_active_ack=playing[-1]['b'],closing_samples=sum(r['n']for r in closing),
          closing_low=min((r['low']for r in closing),default=None),closing_max=max((r['high']for r in closing),default=None),observations=sum(x['n']for x in z),
          start_max=max(x['high']for x in opening),live_max=max(x['high']for x in playing),
          resident_max=max(x['resident']for x in z),peak=max(x['peak']for x in z),
          blocks=len(playing),distinct_rooms=len(set(x['room']for x in playing)),observed_change=round(playing[-1]['end']-playing[0]['begin'],3)))
    verify(0<d['all_busy']<=d['count'] and max(t['live_max']for t in rows)<=d['coincident']+.01 and
        d['coincident']<=sum(t['peak']for t in rows)+.01 and all(t['observations']<=d['count']for t in rows),'overlap')
    return dict(rows=rows,total=sum(t['frames']for t in rows),width=len(rows),coincident=d['coincident'],
         highest=max(t['peak']for t in rows),pressure=d['alarms']>0 or d['page_range'][1]>d['page_range'][0])
def replay(x):
    verify(x['schema']=='resource-observations/v1'and len(x['groups'])>0,'input')
    seen=set()
    for t in x['groups']:
        verify(t['watch']not in seen and summarize(t['sample'])==t['summary'],'deduplication')
        seen.add(t['watch'])
    return [t['summary']for t in x['groups']]
if __name__=='__main__':
    for v in replay(json.loads(Path(sys.argv[1]).read_bytes())):print(v['width'],v['total'],v['highest'],v['coincident'],v['pressure'])
