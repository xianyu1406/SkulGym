"""Compare observed actor traces, never pool them with the engine-only measurements."""
from actor_review import load_actor
from engine_run import *
import itertools,numpy as np,gzip
from statistics import geometric_mean

COLUMNS={'input':('requested','held','pressed','released','sampled'),
    'world':('room','roomAfter','x','y','footX','footY','hp','maxHp','shield','damage','taken','kills','bosses','gold','bones','enemyCount','cleared','blocked','dialogue','interacting','hasDash','invulnerable','dashCd'),
    'clock':('scale','fixedDt','step_dt','globalDt'),
    'forecast':('predictions0','predictions1','risk9','harm3','harm21','exposed9','legacyRisk','expectedStrike','impactOffset','guardResponses')}
NAMES=('map','skull','second','policyAction','why')

def first(flags):
    idx=np.flatnonzero(flags)
    return dict(changes=len(idx),first=int(idx[0])if len(idx)else None)
def compare(left,right):
    a,_,_,x=left;b,_,_,y=right
    n=min(len(a['tick']),len(b['tick']));summary={};any_diff=np.zeros(n,dtype=bool)
    for group,keys in COLUMNS.items():
        different=np.zeros(n,dtype=bool)
        for key in keys:different|=a[key][:n]!=b[key][:n]
        if group=='clock':
            different|=(a['fixedAfter']-a['fixed'])[:n]!=(b['fixedAfter']-b['fixed'])[:n]
        summary[group]=first(different);any_diff|=different
    for key in NAMES:
        different=np.fromiter((x[int(m)]!=y[int(l)]for m,l in zip(a[key],b[key])),count=n,dtype=bool)
        summary[key]=first(different);any_diff|=different
    return dict(through=n,groups=summary,core=first(any_diff),common_prefix=first(any_diff)['first']if np.any(any_diff)else n)

def evaluate(tag,proof,out):
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(proof)+'.json');q=read(f)
    p=e/'work'/(slug(tag)+'.json');s=read(p)
    must(q['accepted']and q['scope']=='workers'and q['study']==sha(p)and len(q['rows'])==8,'worker assignment')
    results=[]
    for i in (0,4):
        trials=q['rows'][i:i+4];roles=s['allocation'][i:i+4];states=[];witness=[];pairs=[]
        case=trials[0]['case']
        must(all(w['initial']==roles[0]['initial']for w in roles)and
             [w['workers']for w in roles]in ([0,1,1,0],[1,0,0,1]),'balanced')
        for t,r in zip(trials,roles):
            folder=e/'实验'/r['label']/'slot01'
            must(all(sha(folder/k)==v for k,v in t['measurement'].items())and t['case']==r['case']==case,'source')
            states.append(load_actor(folder))
            with gzip.open(folder/'states.jsonl.gz','rb')as stream:digest=hashlib.sha256(stream.read()).hexdigest()
            witness.append(dict(inputs=sha(folder/'actions.bin'),observations=digest,terminal=t['terminal'],events=t['events'],
               workers=t['workers'],actual=t['actual'],requested=t['target'],wall=t['active_s'],inclusive=t['inclusive'],
               cpu=t['cpu_s'],peak=t['safety']['peak_private'],time=t['controls']['instrumented_us']))
        for a,b in itertools.combinations(range(4),2):
            u=compare(states[a],states[b]);x,y=trials[a],trials[b]
            same=(x['actual']==y['actual']==x['target']==y['target']and x['terminal']==y['terminal']and x['start']==y['start']and
            x['progress']==y['progress']and u['core']['changes']==0)
            pairs.append(dict(**u,left=a,right=b,trace=bool(same),
                 point_log=witness[a]['observations']==witness[b]['observations']))
        total={}
        for j in [0,1]:
            tr=[m for m,r in zip(trials,roles)if r['workers']==j]
            frames=sum(v['actual']for v in tr);wall=sum(v['active_s']for v in tr)
            total[str(j)]=dict(controls=frames,active=wall,rate=frames/wall,inclusive=frames/sum(v['inclusive']for v in tr),
             cpu_per10k=10000*sum(r['cpu_s']for r in tr)/frames,peak=max(r['safety']['peak_private']for r in tr))
        matched=all(v['trace']for v in pairs);strict=matched and all(v['point_log']for v in pairs)
        result=dict(case=case,comparable_projection=matched,identical_sparse_logs=strict,observations=witness,comparisons=pairs,summary=total)
        if matched:
            result['conditional_contrast']={k:total['1'][k]/total['0'][k]for k in ('rate','inclusive','cpu_per10k','peak')}
        print(case,matched,strict,'hz',round(total['0']['rate']),round(total['1']['rate']),[x['common_prefix']for x in pairs])
        results.append(result)
    save(e/'核验'/(slug(out)+'.json'),dict(raw=sha(f),methods=sha(Path(__file__)),data=results,
        scope='Same in-game policy and model files. Even equality of the captured actions and visible traces omits internal RNG, unobserved state and some device-edge signals. This is not the complete-engine performance baseline.'))
if __name__=='__main__':evaluate(*sys.argv[1:4])
