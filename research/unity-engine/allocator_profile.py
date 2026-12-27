"""Read-only checks on aggregate Unity pool counters in existing fixed-work runs."""
from pathlib import Path
import csv,hashlib,json,statistics,sys,os
from collections import defaultdict

M=1024*1024
def verify(x,t):
    if not x:raise ValueError(t)
def read(f):return json.loads(f.read_bytes())
def sha(f):
    with f.open('rb')as h:return hashlib.file_digest(h,'sha256').hexdigest()
def extract(values,count):
    verify([p['tick']for p in values]==list(range(0,count,120))and len({a['room']for a in values})==1,'single map')
    fields=('allocated','reserved','unused','monoUsed','monoHeap','managed')
    verify(all(all(t[k]>=0 for k in fields)and t['gc']>=0 and t['unused']<=t['reserved']and
           t['allocated']<=t['reserved']and t['monoUsed']<=t['monoHeap']for t in values),'memory counters')
    verify(all(b['gc']>=a['gc']for a,b in zip(values,values[1:])),'collection count')
    first=values[0];last=values[-1]
    return dict(samples=len(values),pools_changed=any(v['reserved']!=first['reserved']for v in values),
       first_reserved=first['reserved']/M,change=(last['reserved']-first['reserved'])/M,
       gc=last['gc']-first['gc'],min_unused=min(p['unused']for p in values)/M,
       capacity_gap=max(abs(a['reserved']-a['allocated']-a['unused'])for a in values)/M,
       **{k:max(a[k]for a in values)/M for k in fields})
def summarize(items):
    seen=set();groups=defaultdict(list)
    for item in items:
        token=(item['label'],item['slot'])
        verify(token not in seen and item['peak']>0 and item['source'],'same client')
        seen.add(token);groups[item['case']].append(item)
    report={}
    for c,rows in groups.items():
        def bounds(k):
            r=[v[k]for v in rows]
            return [round(float(g(r)),4)for g in (min,statistics.median,max)]
        report[c]=dict(processes=len(rows),observations=sum(r['samples']for r in rows),
           changing_reserved=sum(r['pools_changed']for r in rows),
           ranges={k:bounds(k)for k in ('peak','allocated','reserved','unused','min_unused','monoHeap',
                       'monoUsed','managed','first_reserved','gc','capacity_gap','change')})
    return report
def derive(lab,evidence,tags):
    cases=[];studies={}
    for tag in tags:
        verify(tag.isidentifier()and tag not in studies,'tag')
        path=evidence/'核验'/(tag+'_report.json');doc=read(path)
        verify(doc['approved_for_comparison']and doc['protocol']==sha(evidence/'work'/(tag+'.json')),'work')
        studies[tag]=sha(path)
        for r in doc['runs']:
            stats=r['measurements'];sig=r['signature'];key=r['label']
            receipt=evidence/'work'/(tag+'-receipts')/(key+'.verified.json')
            verify(r['sha']==sha(receipt)and sig['build']=='pureclock26'and sig['threads']==1 and
                 sig['flags']['LAB_MEMORY']=='1'and read(receipt)['results']==stats and stats['finished'],'signature')
            for j,lane in enumerate(stats['lanes'],1):
                f=evidence/'实验'/key/('slot%02d'%j)/'heap-000.tsv'
                verify(lane['zero_ai']and lane['frames']==sig['frames']and sha(f.parent/'meter-000.f64')==lane['meter'],'fixed inputs')
                with f.open('rt',encoding='utf-8-sig')as h:rows=[{k:int(v)for k,v in p.items()}for p in csv.DictReader(h,delimiter='\t')]
                cases.append(dict(label=key,case=r['profile'],depth=sig['depth'],width=r['width'],slot=j,
                    source=sha(f),trace=lane['meter'],receipt=r['sha'],**extract(rows,lane['frames'])))
    index=read(evidence/'核验/grouped_phase27.json')
    peaks={g['identity']:g['lanes']for group in index['groups']for g in group['groups']}
    for t in cases:t['peak']=peaks[t['receipt']][t['slot']-1]['peak']
    verify(sum(len(s)for s in peaks.values())==len(cases)and index['valid']and
       index['engine']==sha(lab/'content/UnityPlayer.dll')and set(tags)==set(index['basis']),'one per actor')
    return dict(schema='unity-visible-reservation/v1',method=sha(Path(__file__)),data=cases,summary=summarize(cases),
          studies=studies,source=sha(evidence/'核验/grouped_phase27.json'),
          limits='Sample maxima and Windows process lifetime peaks need not coincide. Pool reserve may be reusable, not returned to the OS. Managed counters may overlap; do not add or subtract categories.')
if __name__=='__main__':
    if sys.argv[1]=='measure':
        verify(sys.argv[2].isascii()and sys.argv[2].isidentifier(),'output')
        e=Path(os.environ['SKUL_EVIDENCE']);doc=derive(Path(os.environ['SKUL_LAB']),e,sys.argv[3:])
        with (e/'核验'/(sys.argv[2]+'.json')).open('x',encoding='utf8')as f:json.dump(doc,f,allow_nan=False,indent=1)
    else:doc=read(Path(sys.argv[1]))
    verify(doc['summary']==summarize(doc['data']),'recompute')
    print(doc['summary'])
