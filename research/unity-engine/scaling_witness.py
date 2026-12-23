"""Check fixed input and non-deterministic state exposure under concurrent readers."""
from engine_run import *
from time_review import Trace
from delivery_audit import account
from contact_review import proof
from collections import defaultdict
from itertools import combinations
import numpy as np

def describe(t):
    fields='room roomNext delta speed fixedDt px py vx vy hp hpmax damage taken kills bosses gold bone'.split()
    def matrix(names):return np.column_stack([t(k)for k in names])
    return dict(commands=matrix('held sampled pressed released'.split()),
                state=matrix(fields),rng=matrix(['random'+v for v in 'ABCD']),
                steps=(t('fixedNext')-t('fixed'))[:,None],suggested=t('proposed')[:,None])

def schedule(key,out,diagnostic=False):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');plan=read(p)
    tracks=[];counts=Counter();unmeasured={}
    for cmd in plan['jobs']:
        name=slug(cmd[0]);d=e/'实验'/name
        if not(d/'timing.json').exists():
            must(diagnostic,'missing assigned run')
            unmeasured[name]='interrupted'if d.exists()else 'not_started'
            if d.exists():
                s=read(d/'safety.json')
                must(s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged']and
                     not any(d.glob('slot*/meter-*.f64')),'partially controlled')
            continue
        opt=read(d/'manifest.json')['options']
        safe=read(d/'safety.json')
        must(not safe['faults']and safe['no_clients']and safe['original_binaries_unchanged']and safe['save_unchanged'],'safety')
        for i in range(opt['slots']):
            h=d/('slot%02d'%(i+1))
            for j in range(opt['repeats']):
                t=Trace(h,j)
                proof0=account(h/('meter-%03d.f64'%j))
                must(proof0['complete']and proof(h,j)['complete']and t.num==opt['frames'],'readback')
                counts['frames']+=t.num;counts['epochs']+=1
                kind='single'if opt['slots']==1 else opt['extra']['LAB_REPLICA']
                tracks.append((dict(name=name,slot=i+1,epoch=j,category=kind,inputs=t.num,digest=proof0['masks'],
                            source=sha(h/('meter-%03d.f64'%j)),outcome={k:t.latest[k]for k in 'hp damage taken kills room gold chapter'.split()}),describe(t)))
    comparisons=[];groups=defaultdict(Counter)
    for (x,a),(y,b)in combinations(tracks,2):
        must(x['digest']==y['digest']and x['inputs']==y['inputs'],'script')
        kind='/'.join(sorted([x['category'],y['category']]))
        which='same_process'if x['name']==y['name']and x['slot']==y['slot']else 'sibling'if x['name']==y['name']and x['epoch']==y['epoch']else 'separate'
        q=groups[kind];q['pairs']+=1
        if which=='sibling':q['sibling_pairs']+=1
        comparison=dict(category=kind,pair=which,trace=[v['source']for v in [x,y]])
        for k,field in a.items():
            at=np.flatnonzero(np.any(field!=b[k],axis=1))
            if not len(at):q[k]+=1
            comparison[k]=dict(changed=len(at),first=int(at[0])if len(at)else None)
        if x['outcome']==y['outcome']:q['outcome']+=1
        comparisons.append(comparison)
    data=envroot('SKUL_EVIDENCE')/'核验'/(slug(out)+'.json')
    save(data,dict(protocol=sha(p),code=sha(Path(__file__)),trajectories=[v[0]for v in tracks],pairs=comparisons,
         summary=groups,counts=counts,unmeasured=unmeasured,limits='A single script on one startup profile. Repeated pairs are dependent. State here is a numeric projection, not a full clone.'))
    print('PARTIAL concurrent sample'if unmeasured else 'PASS concurrent input verification',dict(counts),unmeasured)
    for k,v in groups.items():print(k,dict(v))
if __name__=='__main__':schedule(*sys.argv[1:3],diagnostic='--measured-only'in sys.argv[3:])
