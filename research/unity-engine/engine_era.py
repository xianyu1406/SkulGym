"""Re-test two fixed-input environments and both job settings in one time window.
Only the setting contrasts within an environment isolate the worker count.
"""
from engine_sets import *
from itertools import permutations

ORDER=((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))

def ordering():
    series=[]
    for j in range(4):
        for scene in (('hero','tree')if j%2==0 else ('tree','hero')):
            arm=ORDER[j]if scene=='hero'else ORDER[3-j]
            series.append((scene,arm))
    return series

def variant(scene,arm):
    must(type(arm)is int and arm in range(4),'cell')
    x=condition(scene,workers=arm%2,build='candidate01'if arm<2 else'pureclock26')
    e=envroot('SKUL_EVIDENCE')
    if arm<2:
        before=read(e/'work/raw_worker26.json')
        jobs=[a for a in before['jobs']if a[a.index('--case')+1]==scene and int(a[a.index('--threads')+1])==x['threads']]
        must(len(jobs)==2,'earlier controls')
        x['flags']=dict(before['extra'])
        for j in jobs:
            must(j[j.index('--build')+1]==x['build']and int(j[j.index('--frames')+1])==x['frames']and
                 json.loads(j[j.index('--extra')+1])==x['flags']and j[j.index('--mode')+1]=='engine'and
                 j[j.index('--tape')+1]=='@runs/'+donor(scene)['name']+'/slot01/actions.bin','reference conditions')
    else:
        z=read(e/'work/core_epoch26.json')
        must(any(v['flags']==x['flags']and v['case']==scene and v['build']==x['build']for v in z['schedule']),'current conditions')
    return x

def valid_design(series):
    for k in ('tree','hero'):
        blocks=[q for scene,q in series if scene==k]
        must(len(blocks)==4 and all(sorted(seq)==list(range(4))for seq in blocks),'complete blocks')
        must(all(set(col)==set(range(4))for col in zip(*blocks)),'position')
        must(Counter((a,b)for u in blocks for a,b in zip(u,u[1:]))==Counter(permutations(range(4),2)),'carryover')
    must(len(series)==8,'both scenes')
def plan(name,until):
    order=ordering();valid_design(order)
    tasks=[variant(scene,j)for scene,keys in order for j in keys]
    register(name,tasks,until,'Four-way crossover within both fixed hero and tree tapes. A/B previous meter and wall clock, C/D current measured environment. A/C default workers, B/D one worker. Old and new applied as observed, including title pacing. No actor. Outcome changes invalidate the complete-work contrast. The comparison is to a measured speed baseline, not uninstrumented game play. All starting times and resource failures must be retained.',
        previous=['raw_worker26_closed','core_epoch26_report','engine_gc26_report','engine_l3_26_report'])

def export(name,dest):
    from era_contrast import compute
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(name)+'_report.json');q=read(f)
    p=e/'work'/(name+'.json');s=read(p);must(q['protocol']==sha(p)and len(q['runs'])==len(s['schedule'])==32,'complete study')
    rows=[];preset=ordering();valid_design(preset)
    for n,(block,order) in enumerate(preset):
        for place,key in enumerate(order):
            j=4*n+place;sample=q['runs'][j];m=sample['measurements'];l=m['lanes'][0]
            needed=variant(block,key);receipt=p.parent/(name+'-receipts')/(sample['label']+'.verified.json')
            must(sample['signature']==signature(needed)and sample['width']==1 and sample['sha']==sha(receipt) and
                 read(receipt)['results']==m and m['inputs']==m['steps']==m['callbacks']==needed['frames']and
                 not m['page_growth']and not m['alarms'] and l['zero_ai'],'condition audit')
            rows.append(dict(block=n,cell=key,position=place,scene=block,frames=m['inputs'],steps=m['steps'],calls=m['callbacks'],
                signature=sample['sha'],mask=l['masks'],workers=l['workers'],active=m['active'],cold=m['inclusive'],
                preparation=l['startup'],reset=l['reset'],cpu10k=m['cpu_per10k'],private=m['peak'],mean=m['mean'],
                p95=m['p95'],p99=m['p99'],complete=m['finished'],aligned=all(x['equivalent']for x in sample['against_reference'])and q['cases'][block]['all_matched']))
    result=compute(rows)
    data=dict(schema='engine-era/1',samples=rows,result=result,protocol=sha(p),review=sha(f),program=s['binaries'],
        method=sha(Path(__file__)),source=sha(here/'era_contrast.py'),
        scope='Same-time instrumented configurations. Only two fixed scenes. No policy or rendering, observed gameplay projections required. This is not generalization, full-route speed or retail gameplay.')
    save(dest,data)
    print('EXPORTED',len(rows),sha(dest))
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]))
    else:export(sys.argv[1],Path(sys.argv[2]))
