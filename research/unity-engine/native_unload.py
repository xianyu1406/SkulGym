"""Account for the engine's own spontaneous unload events, with no forced cleanup.
Report unpaired lines and do not equate object counts with allocated bytes.
"""
import math
import re
import sys
from pathlib import Path
from statistics import median
from engine_run import envroot,slug,sha,read,save,must
from evidence import readrows

OBJECTS=re.compile(r'Unloading (\d+) unused Assets to reduce memory usage\.\s+Loaded Objects now:\s+(\d+)\.')
COST=re.compile(r'Total:\s*([\d.]+) ms \(FindLiveObjects:\s*([\d.]+) ms CreateObjectMapping:\s*([\d.]+) ms MarkObjects:\s*([\d.]+) ms\s+DeleteObjects:\s*([\d.]+) ms\)')
FIELDS=('total','live','map','mark','delete')
def parse(lines):
    events=[];errors=[];pending=None
    for num,text in enumerate(lines,1):
        if 'Loaded Objects now:' in text or 'unused Assets to reduce' in text:
            if pending is not None:errors.append([pending['line'],'no timing'])
            hit=OBJECTS.search(text);pending=None
            if hit:
                removed,left=map(int,hit.groups())
                pending=dict(line=num,unloaded=removed,loaded=left)
            else:errors.append([num,'object format'])
        if 'FindLiveObjects:' in text or 'CreateObjectMapping:'in text:
            hit=COST.search(text)
            if not hit:errors.append([num,'clock format']);continue
            if pending is None:errors.append([num,'time only']);continue
            vals=list(map(float,hit.groups()))
            residual=vals[0]-math.fsum(vals[1:])
            if not all(math.isfinite(t)and t>=0 for t in vals)or abs(residual)>.01:
                errors.append([num,'unclosed time'])
            events.append(dict(pending,end=num,residual=residual,**dict(zip(FIELDS,vals))))
            pending=None
    if pending is not None:errors.append([pending['line'],'no timing'])
    return events,errors
def lane(folder,record,wall):
    path=folder/'player.log'
    rows,errors=parse(path.read_text('utf-8-sig',errors='replace').splitlines())
    totals={k:math.fsum(r[k]for r in rows)/1000 for k in FIELDS}
    targets=[r['loaded']for r in rows]
    return dict(source=sha(path),raw=rows,events=len(rows),errors=errors,closed=bool(not errors and rows and totals['total']<=wall),
        cpu=record['cpu'],terminal=record['cause'],observed=wall,sums=totals,
        initial=targets[0]if targets else None,highest=max(targets)if targets else None,
        last=targets[-1]if targets else None,no_asset=sum(r['unloaded']==0 for r in rows))
def pool(rows):
    kept=[s for s in rows if s['closed']]
    if not kept:return dict(valid=0)
    elapsed=sum(s['observed']for s in kept)
    costs={k:sum(s['sums'][k]for s in kept)for k in FIELDS}
    return dict(valid=len(kept),total=len(rows),events=sum(s['events']for s in kept),seconds=elapsed,
         no_asset=sum(s['no_asset']for s in kept),costs=costs,share=costs['total']/elapsed,
         mark=costs['mark']/costs['total']if costs['total']else None,
         peak_private=max(s['private']for s in kept),peak_resident=max(s['resident']for s in kept),
         last_count_median=median(s['last']for s in kept))
def run(name,labels):
    e=envroot('SKUL_EVIDENCE');dst=e/'核验'/(slug(name)+'_unload.json');data=[];inputs={}
    must(labels and len(labels)==len(set(labels)),'studies')
    for key in labels:
        f=e/'核验'/(slug(key)+'_rooms.json');g=e/'实验'/(key+'_clients');q=read(f)
        events=read(g/'timing.json')['members'];ticket=read(e/'work'/(key+'-receipts')/'exit.json')
        must(q['qualified']and q['watch']==sha(g/'resources.jsonl')and ticket['sources']['timing.json']==sha(g/'timing.json')and
             q['references']==sha(e/'work'/(key+'-receipts')/'exit.json'),'monitor')
        inputs[key]=sha(f);monitor=list(readrows(g/'resources.jsonl'))
        for r in q['lanes']:
            i=r['slot'];w=next(t for t in events if t['slot']==i)
            must(w['wall']>=r['elapsed']and w['records'][0]['frames']==r['n'],'same run')
            samples=[s['processes'][str(i)]for s in monitor if str(i)in s['processes']]
            z=lane(g/('slot%02d'%i),r,w['wall'])
            data.append(dict(z,source_tag=key,case=q['case'],slot=i,width=q['width'],
                private=max(t['peak_private']for t in samples),resident=max(t['peak_rss']for t in samples)))
            if not z['closed']:print('INCOMPLETE',key,i,z['errors'][:4])
    groups={k:pool([z for z in data if z['case']==k])for k in sorted({s['case']for s in data})}
    result=dict(code=sha(Path(__file__)),sources=inputs,summary=groups,rows=data,
        scope='Each client duration includes startup and exit. Shared time is counted per process. Counter and log availability are distinct from storage and residency. No provenance for the log before first derived digest.')
    if dst.exists():must(result==read(dst),'repeat')
    else:save(dst,result)
    print(groups)
if __name__=='__main__':run(sys.argv[1],sys.argv[2:])
