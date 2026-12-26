"""Independent four-launch analysis. Estimates never fill missing game states or infer wins."""
from same_input_panel import *
from itertools import combinations
from statistics import geometric_mean
from evidence import GROUPS

def ci(values,ratio=True):
    x=np.array(values,dtype='f8')
    must(x.ndim==1 and np.all(np.isfinite(x)),'interval observations')
    n=len(x)
    if not n:return None
    if ratio:
        must(min(x)>0,'positive ratios')
        x=np.log(x)
    rng=np.random.default_rng(261227)
    averages=x[rng.integers(0,n,size=(20000,n))].mean(axis=1)
    conv=lambda q:float(math.exp(q)if ratio else q)
    return dict(n=n,point=conv(x.mean()),interval=[conv(q)for q in np.quantile(averages,[.025,.975])]if n>=2 else None)
def boundary(t,u,limit):
    n=min(t.num,u.num);bad=np.zeros(n,dtype=bool);keys=np.zeros_like(bad)
    counts={}
    for layer,fields in GROUPS.items():
        if layer=='physics':
            v=(t('fixedNext')[:n]-t('fixed')[:n])!=(u('fixedNext')[:n]-u('fixed')[:n])
        else:v=np.logical_or.reduce([t(k)[:n]!=u(k)[:n]for k in fields])
        counts[layer]=int(v.sum());bad|=v
    for k in ('mask','held','pressed','released','sampled'):
        keys|=t(k)[:n]!=u(k)[:n]
    for k in ('bind','unity','unityNext'):
        keys|=(t(k)[:n]-t('unity')[0])!=(u(k)[:n]-u('unity')[0])
    bad|=keys
    diff={k:int(np.count_nonzero(t(k)[:n]!=u(k)[:n]))for k in ('inputRepeat','inputDouble','inputClear','globalDt')}
    i=np.flatnonzero(bad);first=int(i[0])if len(i)else n
    match=projection(t,u)
    must(n<=limit and (not match['equivalent']or first==n),'projection consistency')
    return dict(common=n,prefix=first,missing=limit-n,changes=int(bad.sum()),keys=int(keys.sum()),fields=counts,
        state_match=match['equivalent'],complete=match['equivalent']and n==limit,extras=diff,
        distance=(int(bad.sum())+limit-n)/limit)
def effect(records,orders):
    def arm(code):return [r for r,k in zip(records,orders)if k==code]
    a,b=arm('original'),arm('geometry')
    must(len(a)==len(b)==2,'two independent observations in each cell')
    return geometric_mean(b)/geometric_mean(a)
def row_times(trace,n):
    must(0<n<=trace.num,'unseen suffix')
    # The recorded native input boundary starts an interval and the end stamp
    # follows the actual Unity tick. The next-batch request time is separate.
    total=(trace('endstamp')[n-1]-trace('stamp')[0])/trace.frequency
    must(total>0,'nonpositive duration')
    return n/total

def group(p,s,j):
    base=s['blocks'][j];limit=base['frames']
    homes=[];traces=[];roles=[];kinds=Counter()
    for i in range(j*4,j*4+4):
        command=s['jobs'][i];name=command[0];k=s['roles'][name]
        file=p.parent/(p.stem+'-receipts')/(name+'.verified.json')
        v,t=check_job(p,s,i)
        must(read(file)==json.loads(json.dumps(v))and command==row(p.stem,base,i%4,'drawless26',k),'closed allocation')
        traces.append(t);roles.append(k);homes.append(v)
        kinds[k]+=1
    must(kinds==Counter({'geometry':2,'original':2})and roles[0]==roles[3]and roles[1]==roles[2],'order')
    pairs=[]
    for i,k in combinations(range(4),2):
        d=boundary(traces[i],traces[k],limit)
        pairs.append(dict(left=i,right=k,kind=roles[i]if roles[i]==roles[k]else'between',**d))
    prefix=min(q['prefix']for q in pairs);complete=all(v['complete']for v in pairs)
    dis={k:statistics.fmean(r['distance']for r in pairs if r['kind']==k)for k in ('original','geometry','between')}
    dis.update(against_normal=dis['between']-dis['original'],
               against_both=dis['between']-(dis['original']+dis['geometry'])*.5)
    score={}
    if complete:
        score.update({k:effect([h['metrics'][k]for h in homes],roles)for k in ('rate','cold','cpu_per10k','p95','p99','peak')})
        score['canvas']=effect([h['evidence']['canvas_us']for h in homes],roles)
    if prefix>=120:score['shared']=effect([row_times(t,prefix)for t in traces],roles)
    return dict(index=j,room=base['type'],difficulty=base['difficulty'],limit=limit,strict=complete,prefix=prefix,
      original_match=all(r['complete']for r in pairs if r['kind']=='original'),
      variant_match=all(r['complete']for r in pairs if r['kind']=='geometry'),
      comparisons=pairs,distances=dis,score=score,records=homes,treatments=roles)
def summarize(rows):
    selected=[r for r in rows if r['strict']];effects={};totals={}
    for field in ('rate','cold','cpu_per10k','p95','p99','peak','canvas','shared'):
        values=[r['score'][field]for r in rows if field in r['score']]
        effects[field]=ci(values)
    distances={k:ci([r['distances'][k]for r in rows],False)for k in ('original','geometry','between','against_normal','against_both')}
    labels=Counter((r['original_match'],r['variant_match'])for r in rows)
    for choice in ('original','geometry'):
        v=[a for r in rows for m,a in zip(r['treatments'],r['records'])if m==choice]
        x=[q['metrics']for q in v];y=[q['evidence']for q in v]
        totals[choice]=dict(processes=len(x),inputs=sum(r['inputs']for r in x),steps=sum(r['steps']for r in x),callbacks=sum(r['callbacks']for r in x),
            omitted=sum(r['skipped']for r in y),canvas_calls=sum(r['calls']for r in y),
            active_s=sum(r['active']for r in x),inclusive_s=sum(r['inclusive']for r in x),wall_s=sum(a['total']for a in v),
            cpu=sum(r['cpu_observed']for r in x),peak=max(r['peak']for r in x),
            endings=dict(Counter(r['lanes'][0]['terminal']for r in x)),
            exceptions=dict(sum((Counter(r['lanes'][0]['exceptions'])for r in x),Counter())),
            minimum={k:min(r['reserve'][k]for r in x)for k in ('free','available','gpu_free','system_disk')})
    return dict(total=len(rows),strict=len(selected),shared=sum(r['prefix']for r in rows if r['prefix']>=120),
        zero_prefix=sum(r['prefix']==0 for r in rows),matching_both=labels[True,True],matched_only_original=labels[True,False],
        matched_only_candidate=labels[False,True],neither=labels[False,False],effects=effects,distances=distances,measurements=totals)
def review_panel(name,destination):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    panel,prior,blocks=population(e)
    must(s['audit']==checked_sources() and s['blocks']==blocks and s['extra_design']==sha(panel) and s['base']==sha(prior),'frozen sources')
    rows=[group(p,s,i)for i in range(len(blocks))]
    units=summarize(rows)
    strata={k:summarize([r for r in rows if r['room']==k])for k in sorted({r['room']for r in rows})}
    save(e/'核验'/(slug(destination)+'.json'),dict(analysis=sha(Path(__file__)),study=sha(p),rows=rows,summary=units,profiles=strata,
          scope='Engineering-only exposures. Paired ratios apply only to the labelled complete or censored intervals. A failure to reject differences cannot establish equivalence.'))
    for name,z in [('all',units),*strata.items()]:
        print(name,z['total'],z['strict'],z['zero_prefix'],z['effects']['rate'],z['effects']['shared'],z['distances']['against_normal'])
if __name__=='__main__':review_panel(*sys.argv[1:3])
