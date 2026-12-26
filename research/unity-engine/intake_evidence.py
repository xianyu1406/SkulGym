"""Observe host/peer timing disagreement. No historical decision is overturned."""
from engine_run import *
from collections import Counter
import math,csv

def bracket(series,stamp,peers,total):
    left=next((r for r in reversed(series)if r['at']<=stamp),None)
    right=next((r for r in series if r['at']>=stamp),None)
    if not left or not right:return None
    if max(stamp-left['at'],right['at']-stamp)>.55:return None
    def identities(x):return sorted(p['pid']for p in x['processes'].values())
    if identities(left)!=identities(right)or len(peers)!=len(left['processes']):return None
    def summed(values):return sum(min(z,2048)for z in values)
    def point(v):
        mem=[x['private']for x in v['processes'].values()]
        return dict(offset=v['at']-stamp,total=v['available'],private=mem,adjusted=v['available']+summed(mem))
    a=point(left);b=point(right);origin=total+summed(peers)
    low=min(a['adjusted'],b['adjusted']);high=max(a['adjusted'],b['adjusted'])
    return dict(first=a,second=b,original=origin,short_of_both=max(0,low-origin),exceeds_both=max(0,origin-high))

def certified_empty(e,spec):
    p=e/'work'/(slug(spec)+'.json');v=read(p)
    root=e/'work'/(spec+'-receipts');first=v['assignments'][0]['key'];d=e/'实验'/slug(first)
    must(all(not (e/'实验'/slug(q['key'])).exists()for q in v['assignments'][1:]),'a later job started')
    receipt=read(root/(first+'.json'));safe=read(d/'safety.json');raw=d/'resources.jsonl'
    must(receipt['exit']and receipt['source']==sha(p)and receipt['evidence']['safety.json']==sha(d/'safety.json')and
         safe['admissions']==1 and safe['no_clients']and safe['save_unchanged']and safe['original_binaries_unchanged']and
         safe['resources']==sha(raw)and not(d/'timing.json').exists(),'protected interruption')
    h=d/'slot01';aborted=d/'slot02'
    must(read(h/'exit.json')['code']==0 and not read(h/'exit.json')['forced']and read(h/'exit.json')['removed']and
         read(aborted/'exit.json')['code']is None and not (aborted/'admission.json').exists()and
         not any((d/('slot%02d'%i)).exists()for i in range(3,7)),'one normal closure')
    events=list(d.glob('denied-*.json'));must(len(events)==1,'single admission refusal')
    a=read(events[0]);must(a['slot']==2 and a['why']==['reserve swing'],'not a prelaunch swing')
    must(read(h/'e000/entry.json')['frame']==0 and not(h/'e000/result.json').exists()and
         not(h/'sample-000/actions.bin').exists() and not(h/'meter-000.f64').stat().st_size and
         not(h/'sample-000/ledger.bin.gz').stat().st_size,'nonempty game evidence')
    clocks=list(csv.DictReader((h/'time-000.tsv').read_text('utf-8-sig').splitlines(),delimiter='\t'))
    ml=read(h/'sample-000/latency.json')
    must(len(clocks)==1 and not int(clocks[0]['frames'])and not ml['frames']and not any(ml['calls']),'possible controls')
    lines=[json.loads(q)for q in raw.read_bytes().splitlines()]
    must(not any(q['pressure']or q.get('early')for q in lines),'other pressure')
    trial=bracket(lines,a['sample']['at'],a['peers'],a['sample']['available'])
    paths=('slot01/e000/entry.json','slot01/time-000.tsv','slot01/sample-000/latency.json','slot01/exit.json',
          'slot02/exit.json','slot01/meter-000.f64','slot01/sample-000/ledger.bin.gz','preflight.json','safety.json')
    return dict(plan=sha(p),label=first,jobs=len(v['assignments']),measure=trial,minimum=min(z['available']for z in lines),
        origin=read(d/'preflight.json')['facts']['available'],receipt=sha(root/(first+'.json')),denial=sha(events[0]),
        host=a['sample']['available'],peers=a['peers'],base=read(d/'preflight.json')['guard'],until=v['until'],
        raw=sha(raw),requested=6,active=1,confirmed=0,signs={k:sha(d/k)for k in paths})
def compare(snapshot,interruption,out):
    e=envroot('SKUL_EVIDENCE')
    q=certified_empty(e,interruption)
    p=e/'成本'/slug(snapshot);f=p/'attempts.csv'
    must(read(p/'summary.json')['table']==sha(f),'issued sample')
    with f.open(encoding='utf-8-sig')as stream:jobs=[z for z in csv.DictReader(stream)if int(z['admissions'])>=2]
    data=[];cases=Counter()
    for row in jobs:
        h=e/'实验'/slug(row['tag']);raw=h/'resources.jsonl'
        must(sha(raw)==row['resource_digest']and sha(h/'safety.json')==row['safety'],'history')
        lines=[json.loads(k)for k in raw.read_bytes().splitlines()]
        if read(h/'preflight.json')['guard']['instance']!=2048:continue
        for seat in sorted(h.glob('slot*/admission.json')):
            r=read(seat);peers=r.get('peers',[])
            if not peers:continue
            cases['applications_with_held_client']+=1
            b=bracket(lines,r['sample']['at'],peers,r['sample']['available'])
            data.append(dict(key=h.name,slot=seat.parent.name,receipt=sha(seat),history=sha(raw),bracket=b))
            if b:
                cases.update(checked=1,below=int(b['short_of_both']>0),above=int(b['exceeds_both']>0),
                           below32=int(b['short_of_both']>=32),above32=int(b['exceeds_both']>=32))
    save(e/'核验'/(slug(out)+'.json'),dict(previous=sha(f),observations=data,summary=cases,interruption=q,program=sha(Path(__file__)),
        scope='Amounts are adjacent observations. Simultaneity is unknown at the original instant. Host activity, rounding and other allocations can explain deviations. No retrospective approval.'))
    print('Timing checks',cases,'decline',q['measure'],'time lost',q['label'])
if __name__=='__main__':compare(*sys.argv[1:4])
