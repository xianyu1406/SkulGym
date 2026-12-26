"""Timing at the actual double-press decision. One unusual process can create many pairs."""
from double_exposure import count,Trace,table,timestamp_variants
from engine_sets import *
import numpy as np

def inspect_group(name):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(name)+'_report.json');meta=read(p)
    spec=e/'work'/(name+'.json')
    must(meta['approved_for_comparison']and meta['protocol']==sha(spec)and meta['method']==sha(here/'engine_sets.py'),'base')
    groups=defaultdict(list)
    for job in meta['runs']:
        k=job['label'];run=job['signature'];c=job['profile']
        must(run['flags']['LAB_CLOCK']=='simulation'and run['build']=='pureclock26'and run['threads']==1,'clock scope')
        for i,item in enumerate(job['measurements']['lanes']):
            path=e/'实验'/k/('slot%02d'%(i+1));m=path/'meter-000.f64';epoch=path/'epoch-000.tsv'
            t=Trace(path)
            must(item['meter']==sha(m)and t.num==item['frames']==run['frames']and item['zero_ai'],'runtime')
            period=table(epoch);must(not period['previous']and period['frames']==t.num,'one origin')
            offset=period['unscaledStart']
            keys=[t(r).astype('i4')for r in ('pressed','inputDouble','inputClear')]
            stats=count(*keys,offset,[])
            at=np.flatnonzero(keys[0]&2);sample=next((v for v in stats['events']if v['key']==1 and v['first']==1613 and v['second']==1643),None)
            profile=dict(label=k,slot=i+1,action=item['masks'],unit=run['placement'],meter=item['meter'],origin=offset,
                       source=sha(epoch),counts=stats['counts'],near=stats['events'],specified=sample)
            groups[c].append((profile,keys[0],keys[1]&3,t('inputRepeat').astype('i4')))
    results={}
    for c,windows in groups.items():
        rows=[t[0]for t in windows];n=len(rows)
        must(len({x['meter']for x in rows})==n and len({x['action']for x in rows})==1,'identical tape')
        must(all(np.array_equal(t[1],windows[0][1])for t in windows),'same pressed levels')
        summaries={};diffs=[]
        for field,idx in [('directions',2),('long_press',3)]:
            arr=np.stack([t[idx]for t in windows])
            miss=np.where(np.any(arr!=arr[0],axis=0))[0]
            pair_positions=0;outliers=0
            for pos in miss:
                values,counts=np.unique(arr[:,pos],return_counts=True)
                npairs=int((n*n-np.square(counts).sum())//2)
                outliers+=int(n-counts.max())
                pair_positions+=npairs
                if idx==2:
                    diffs.append(dict(at=int(pos),values=dict(zip(map(str,values),map(int,counts))),pairs=npairs))
            summaries[field]=dict(unique_input_indices=len(miss),different_pairs_at_index=pair_positions,
                minority_observations=outliers)
        checks=Counter()
        for v in rows:checks.update(v['counts'])
        signs=Counter()
        for v in rows:
            if v['specified']:signs[str(v['specified']['observed'])]+=1
        results[c]=dict(samples=n,rows=rows,differences=diffs,counts=checks,summary=summaries,designated=signs)
        print(name,c,n,dict(signs),'errors',checks['local_errors'],'pairs',checks['pairs'],'30',checks['at30'],'different',diffs[:6])
    return dict(source=sha(p),cases=results)

def review(names,dest):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    must(len(set(names))==len(names),'single use')
    program=d/'builds/pureclock26/src/AgentLink.cs'
    must('if(a==m.Right)return 1;'in program.read_text('utf8')and
        sha(program)==read(program.parent.parent/'manifest.json')['sources']['AgentLink.cs'],'input field')
    groups={k:inspect_group(k)for k in names};seen=set()
    for a in groups.values():
        for b in a['cases'].values():
            for r in b['rows']:
                must(r['meter']not in seen,'repeated meter');seen.add(r['meter'])
    save(e/'核验'/(slug(dest)+'.json'),dict(code={n:sha(here/n)for n in ('action_clock_audit.py','double_exposure.py','precision_review.py')},
            samples=len(seen),experiments=groups,source=sha(program),scope='Reconstruct the observed boolean for repeat left/right presses. Strict half-second boundary evaluated on the observed Single clock. Do not assign action consumption or a trajectory effect without a separate reader.'))
if __name__=='__main__':review(sys.argv[2:],sys.argv[1])
