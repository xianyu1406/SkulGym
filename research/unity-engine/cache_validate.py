"""A new cohort for a screened placement at increasing load. Do not extend a failed treatment."""
from cache_groups import *
from statistics import geometric_mean

def support(path):
    e=envroot('SKUL_EVIDENCE')
    q=qualify(path)
    # A shared cache group can fit more than six clients. The two-core
    # selection uses disjoint sets and leaves two cores in each group free.
    arm='group'if q['group']['verify_further']else'pair'if q['pair']['verify_further']else None
    must(arm,'no candidate')
    v=read(path);must(v['sources']['trial']==sha(e/'核验/cache_six26_report.json'),'screen support')
    return arm
def prepare(tag,width,until,previous=()):
    e=envroot('SKUL_EVIDENCE')
    screen=e/'核验/balanced-cache_six26.json'
    selected=support(screen)
    must(type(width)is int and width in (6,7,8)and (selected=='group'or width==6),'qualified range')
    must(len(previous)==width-6,'intermediate configuration')
    parents=['engine_l3_26','group_flight26','cache_six26'];sources=['balanced-cache_six26','cache_six26_report']
    for n,parent in enumerate(previous,6):
        f=e/'核验'/(slug(parent)+'_check.json');old=read(f)
        must(old['accepted']and old['placement']==selected and old['width']==n and old['method']==sha(Path(__file__))and
             old['review']==sha(e/'核验'/(parent+'_report.json')),'previous level')
        parents.append(parent);sources.extend([f.stem,parent+'_report'])
    topology=layout();must(len(topology['cache'])==2 and len(topology['cores'])>=16,'tested topology')
    for slot in range(1,width+1):cpus(topology,selected,slot)
    programs={};budgets=[]
    for c in ('tree','hero'):
        for key in ('os',selected):
            base=condition(c,build='pureclock26',cores=key)
            evidence=envelope(parents,base)
            must(any(cold['slots']==(width-1 if width>6 else 6)for cold in evidence['samples']),'capacity evidence')
            programs[c,key]=dict(base,slots=width)
            budgets.append(evidence)
    order=[]
    for j in range(8):
        c=('tree','hero','hero','tree','tree','hero','hero','tree')[j]
        key=selected if (j in (1,3,4,6))^(width==7) else 'os'
        order.append(programs[c,key])
    register(tag,order,until,'Two cold groups per treatment per case. Fixed identical controls and declared default collector. Stagger time order across cases. Use only the candidate supported by the prior six-way screen. Require all exposures and core checks. Progress by one width only if candidate improves active rate in both cases without >5% CPU or p99 regressions. Never use a run with less gameplay as a speed win.',
          previous=sources,envelopes=budgets)
    save(e/'work'/(tag+'.comparisons.json'),dict(input=sha(e/'work'/(tag+'.json')),version=sha(Path(__file__)),choice=selected,
        width=width,arms=[[x['case'],x['placement']]for x in order],
        criterion='Geometric mean of the two cold groups per arm; no rank if protected stop, page growth, missing frame, order mismatch or divergent trajectory. Accept if faster active rate in both scenes, neither CPU nor p99 above 1.05x and no extra safety violations. Each width considered separately. Sensitivity of cold rate is reported.'))
def check(tag):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json')
    s=read(p);meta=read(e/'work'/(tag+'.comparisons.json'));w=meta['width'];t=meta['choice']
    f=e/'核验'/(tag+'_report.json');q=read(f)
    must(meta['input']==q['protocol']==sha(p)and meta['version']==sha(Path(__file__))and
       q['method']==sha(here/'engine_sets.py')and t==support(e/'核验/balanced-cache_six26.json'),'versions')
    must([[x['profile'],x['signature']['placement']]for x in q['runs']]==meta['arms']and all(v['width']==w and
      v['signature']==signature(condition(v['profile'],build='pureclock26',cores=v['signature']['placement']))for v in q['runs']),'intervention')
    accepted=bool(q['approved_for_comparison']);results={}
    for c in ('tree','hero'):
        rows=[x for x in q['runs']if x['profile']==c]
        keys=[v['signature']['placement'] for v in rows]
        must(keys in (['os',t,t,'os'],[t,'os','os',t]),'balanced order')
        if not q['cases'][c]['all_matched']or not q['cases'][c]['complete']:
            results[c]=dict(eligible=False);accepted=False;continue
        values={}
        for k in ('rate','cold','cpu_per10k','p95','p99','peak','aggregate_peak','overlap'):
            a=[r['measurements'][k]for r in rows]
            ratios=[];levels={choice:geometric_mean(v for v,x in zip(a,keys)if x==choice)for choice in ('os',t)}
            for j in (0,2):
                factor=(a[j+1]/a[j]if keys[j]=='os'else a[j]/a[j+1]);ratios.append(factor)
            must(math.isclose(geometric_mean(ratios),levels[t]/levels['os']),'crossover')
            values[k]=dict(levels=levels,ratio=geometric_mean(ratios),individual=ratios)
        ok=values['rate']['ratio']>1 and all(values[x]['ratio']<=1.05 for x in ('p99','cpu_per10k'))
        accepted=accepted and ok
        results[c]=dict(eligible=True,next_level=ok,measures=values)
        print('OBSERVED',c,w,t,ok,*[round(values[v]['ratio'],4)for v in ('rate','cold','cpu_per10k','p99','peak')])
    save(e/'核验'/(tag+'_check.json'),dict(width=w,accepted=accepted,placement=t,
        method=sha(Path(__file__)),review=sha(f),results=results,utc=stamp(),
        limitations='Repeated scenarios, not separate draws from the game. Post-screen verification does not release settings for the full application.'))
    print('EXTEND',accepted)
if __name__=='__main__':
    if sys.argv[1]=='plan':prepare(sys.argv[2],int(sys.argv[3]),float(sys.argv[4]),sys.argv[5:])
    else:check(sys.argv[1])
