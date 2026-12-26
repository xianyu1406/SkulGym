"""Reopen every admission, native reply, private watermark and fixed projection.
A short script never constitutes a certificate for a longer or different game.
"""
from real_capacity import *
from intake_alignment import verify
from evidence import paired,Trace,readrows,result,differences
from width_trials import review_one,equal,describe,prepare
from statistics import geometric_mean as geom
from collections import defaultdict
import csv
import numpy as np

def heap(h):
    with (h/'heap-000.tsv').open(encoding='utf-8-sig')as f:
        items=list(csv.DictReader(f,delimiter='\t'))
    must(items and int(items[0]['tick'])==0,'memory telemetry')
    keys='allocated reserved unused monoUsed monoHeap'.split()
    return dict(samples=len(items),first={k:int(items[0][k])/M for k in keys},
       high={k:max(int(row[k])for row in items)/M for k in keys},
       last={k:int(items[-1][k])/M for k in keys},digest=sha(h/'heap-000.tsv'),
       changes=int(items[-1]['gc'])-int(items[0]['gc']))
def restore(row,observed):
    return all(row[k]==observed[k]for k in ('label','case','build','frames','slots','threads'))
def stock(d,r):
    packet=result(d);meta=read(d/'timing.json')
    out=[];usable=0;issues=Counter();ends=Counter();cpu=0
    for k in range(1,r['slots']+1):
        h=d/('slot%02d'%k);t=Trace(h);q=prepare(h,check_meter=False)
        must(meta['records'][k-1]['records']==[t.end],'stock index')
        if any(q['issues'].values())or not q['terminal_connected']:issues['ledger']+=1
        if t.end['terminal']=='budget'and t.num!=r['frames']:issues['coverage']+=1
        cpu+=t.end['process_cpu'];ends[t.end['terminal']]+=1;usable+=q['live']['fighting']['n']
        out.append(dict(slot=k,frames=t.num,chapter=t.latest['chapter'],room=t.latest['room'],terminal=t.end['terminal'],ledger=q['ledger'],actions=q['control_path']))
    stats=packet['resource'];act=meta['interval']
    return dict(issues=issues,inputs=packet['frames'],active=act,inclusive=packet['wall'],usable=usable,
            control_hz=packet['rate'],inclusive_hz=packet['cold_rate'],combat_hz=usable/act,combat_inclusive=usable/packet['wall'],
            cpu=1.e4*cpu/packet['frames'],peak=max(stats['peak_private'].values()),live_peak=stats['sum_private_peak_observed'],
            stats=stats,rows=out,terminals=ends)
def inspect_run(p,s,i):
    e=envroot('SKUL_EVIDENCE');r=s['schedule'][i];n=r['slots'];k=r['label']
    d=e/'实验'/k;book=p.parent/(p.stem+'-receipts')
    admitted=book/(k+'.entry.json');intake=read(admitted);receipt=read(book/(k+'.json'))
    must(receipt['code']==0 and receipt['study']==intake['hash']==sha(p)and
         set(receipt['receipts'])=={'safety.json','timing.json','manifest.json','preflight.json'}and
         all(sha(d/a)==v for a,v in receipt['receipts'].items()),'session files')
    m=read(d/'manifest.json');g=budget(s,r);g0=dataclasses.asdict(g)
    ready=read(d/'preflight.json');obs=m['options'];z=runtime(s,r)
    must(m['intake']==sha(admitted)and intake['permitted']and intake['index']==i and len(intake['windows'])>=2 and
         intake['guard']==g0==ready['guard']and not ready['denied']and ready['slots_requested']==n,'admission')
    must(m['protocol']==sha(p)and restore(r,obs)and m['placement']==r['placement']and m['gc']==MODES[r['setting']]and
         m['wrapper']==s['methods']['real_capacity.py']and m['driver']==s['methods']['engine_run.py']and
         read(e/'基准/design02.json')['cases'][r['case']]==m['case']and obs['extra']==z.extra,'registered options')
    base=ready['facts']['page_total'];size=needed_disk(r['frames'],960,1,1)
    extra=512 if r['case']=='tree'else 1408
    must(intake['log_mib']==size and intake['extra']==extra,'reserve')
    for q in intake['windows'][-2:]:
        tests=[allowance(g,x,[],n,extra,size,e.drive[0])for x in q['samples']]
        v=[x['available']for x in q['samples']]
        must(q['ok']and tests==q['tests']and not any(y['causes']for y in tests)and len(v)==8 and max(v)-min(v)<=384 and
             all(t['page_total']==base for t in q['samples']),'preflight')
    mock=argparse.Namespace(guard=g,capacity=n,extra=extra,disk_forecast=size,e=e,base_page=base)
    if r['build']=='stock':
        a=stock(d,r);parts=[]
    else:
        pseudo=dict(design=s['design'],allocation=[[r['case'],r['frames'],n]],jobs=[[k]],settings=z.extra,
           phase='fixed'if r['case']=='tree'else'auto',versions=s['binaries'],input_sha=s['controls'])
        a,parts=review_one(d,pseudo,n)
    issues=Counter(a['issues']);lanes=[]
    if a['stats']['pressure']:issues['pressure']=a['stats']['pressure']
    observations=list(readrows(d/'resources.jsonl'))
    early=sum(bool(x.get('early'))for x in observations)
    if early:issues['early']=early
    if any(x['page_total']!=base for x in observations):issues['pagefile']+=1
    if a['peak']>=g.ceiling:issues['ceiling']+=1
    if parts:
        ref=Trace(e/'实验/steady_fixed26_00_w1/slot01')
        compare=describe(ref)
        must(len(parts)==n and ref.num==r['frames'],'reference scope')
    for j in range(1,n+1):
        h=d/('slot%02d'%j);proof=read(h/'admission.json');cpu=read(h/'placement.json')
        must(proof['slot']==j and proof['dll']==s['binaries'][r['build']]and
            sorted(cpu['actual'])==cpus(s['topology'],r['placement'],j)and cpu['mode']==r['placement'],'process identity')
        verify(proof['paired'],g,lambda x,y:Pool.condition(mock,x,y))
        must(Pool.condition(mock,proof['sample'],proof['peers'])==proof['paired']['legacy'],'old admission')
        t=Trace(h);b=t.latest
        lane=dict(slot=j,private=a['stats']['peak_private'][str(j)],timing={k:t.end[k]for k in
          ('reset','wall','process_cpu','steps','startup','frames','rate','terminal')},
          last={k:b.get(k)for k in ('chapter','stage','room','kills','bossKills','taken','damage','hp','maxHp','outcome','playSeconds','deaths','wins')},
          latest=sha(t.folder/'latest.json'),initial=sha(t.folder/'entry.json'),admission=sha(h/'admission.json'),
          close=sha(h/'exit.json'),placement=sha(h/'placement.json'))
        if r['build']!='stock':
            lane.update(heap=heap(h),slices={f:float(t(f).mean())for f in ('observe','decide','record','total','agentTotal')})
            if parts:
                q=paired(ref,t);u=equal(compare,parts[j-1])
                if not u['aligned']or q['observations']['changed']or not all(q['endpoint'].values())or not q['terminal_equal']:issues['projection']+=1
                lane.update(fixed=u,checks=q,reference=sha(ref.slot/'meter-000.f64'),
                    ancillary={f:differences(t(f)!=ref(f))for f in ('inputRepeat','inputDouble')})
        lanes.append(lane)
    return dict(method=sha(Path(__file__)),study=sha(p),receipt=sha(book/(k+'.json')),condition=r,
       elapsed=receipt['elapsed'],n=a['inputs'],rate=a['control_hz'],peak=a['peak'],issues=dict(issues),
       stats=a,lanes=lanes,coverage='Metered tick and native callbacks'if r['build']!='stock'else 'Frozen policy ledger and endpoints only')
def collect(name,report):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    must(s['methods']==source_hashes(),'analysis identity')
    g=defaultdict(list);digests={};problems=[]
    for i,row in enumerate(s['schedule']):
        k=row['label'];f=p.parent/(name+'-receipts')/(k+'.verified.json')
        v=inspect_run(p,s,i)
        must(json.loads(json.dumps(v,allow_nan=False))==read(f),'independent replay '+k)
        digests[k]=sha(f);a=v['stats']
        if v['issues']:problems.append(k)
        label='/'.join(str(row[t])for t in ['build','case','frames','threads','setting','placement','slots'])
        g[label].append(dict(rate=v['rate'],inclusive=a['inclusive_hz'],dispatch=v['n']/v['elapsed'],peak=v['peak'],
           combat=a['combat_hz'],combat_inclusive=a['combat_inclusive'],cpu=a['cpu'],peak_group=a['live_peak'],elapsed=v['elapsed'],
           floor_commit=a['stats']['minimum']['available'],floor_ram=a['stats']['minimum']['free'],
           heap=max((b['heap']['high']['monoHeap']for b in v['lanes']if 'heap'in b),default=0),gc=sum(b['heap']['changes']for b in v['lanes']if 'heap'in b),
           p95=a.get('p95'),p99=a.get('p99')))
    groups={}
    for k,items in g.items():
        def stat(a):
            vals=[v[a]for v in items if v[a]is not None]
            if vals:return dict(average=statistics.fmean(vals),low=min(vals),high=max(vals),geom=geom(vals)if min(vals)>0 else None)
        groups[k]=dict(runs=len(items),statistics={a:stat(a)for a in items[0]},values=items)
    save(e/'核验'/(slug(report)+'.json'),dict(method=sha(Path(__file__)),study=sha(p),verified=digests,problems=problems,groups=groups))
    print('COLLECTED',name,len(digests),'problems',problems)
def certify(studies,key,case,frames,setting,placement):
    e=envroot('SKUL_EVIDENCE');sources={};samples=0;high=0.;ids=set()
    selected=[];unsafe=[];program=read(e/'核验/rebuild14.json')['comparison']['second']
    certificate=dict(case=case,frames=frames,setting=setting,placement=placement,program=program)
    for name,report in studies:
        p=e/'work'/(slug(name)+'.json');s=read(p);f=e/'核验'/(slug(report)+'.json');data=read(f)
        must(data['study']==sha(p)and not data['problems']and s['methods']==source_hashes()and
             data['method']==sha(Path(__file__))and len(data['verified'])==len(s['schedule']),'closed proof')
        sources[report]=sha(f)
        for r in s['schedule']:
            if not matches(r,certificate,s['binaries'])or r['frames']!=frames:continue
            k=r['label'];q=p.parent/(name+'-receipts')/(k+'.verified.json');v=read(q)
            must(k not in ids and data['verified'][k]==sha(q)and v['condition']==r and not v['issues'],'sample')
            ids.add(k)
            if not all(b['timing']['frames']==frames for b in v['lanes']):unsafe.append(k)
            high=max(high,v['peak']);samples+=r['slots'];selected.append(dict(name=k,slots=r['slots'],high=v['peak'],receipt=sha(q)))
    reserve=64*math.ceil((high*1.2+128)/64)
    ok=not unsafe and len(ids)>=4 and samples>=4 and 192<=reserve-high and reserve<Guard().instance
    result0=dict(certificate,eligible=ok,method=sha(Path(__file__)),reserve=reserve,highest=high,samples=samples,
          cohorts=selected,incomplete=unsafe,sources=sources)
    save(e/'核验'/(slug(key)+'.json'),result0)
    print('RESERVE',case,frames,setting,placement,samples,round(high,2),reserve,ok)
if __name__=='__main__':collect(*sys.argv[1:3])
