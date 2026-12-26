"""Verify the interaction between placement after readiness and overlapped title loading.
Run in the existing three-title isolated code copy. No new Unity program or admission bypass.
"""
from engine_sets import *
from statistics import geometric_mean

def generator():
    f=here/'generation.json';v=read(f)
    must(v['code']==sha(here/'boot_profiles.py')and sorted(v['changes'])==['engine_bench.py','staggered_boot.py']
        and all(sha(here/n)==h[1]for n,h in v['source'].items()) and
        set(p.name for p in here.glob('*.py'))=={n for n in v['source']if n.endswith('.py')},'issued code copy')
    return sha(f)
def cell(c,w,t):
    must(c in ('hero','tree')and type(w)is int and 3<=w<=8 and t in (1,3),'measurement range')
    x=condition(c,build='pureclock26',cores='group',depth=t)
    return dict(x,slots=w,separation=.65 if t==3 else 0.)
def plan(name,width,until,calibration=None,previous=None):
    e=envroot('SKUL_EVIDENCE');g=generator()
    prior=read(e/'核验/cache6_confirm26_check.json')
    must(prior['accepted']and prior['placement']=='group'and prior['width']==6,'verified six')
    inputs=['cache6_confirm26_check','title_release26','hero_efficiency26']
    support=[];rows=[]
    if width==0:
        must(not calibration and not previous,'first screen')
        for n in (3,4):
            for c,depth in [('hero',1),('tree',3),('tree',1),('hero',3),('hero',3),('tree',1),('tree',3),('hero',1)]:
                rows.append(cell(c,n,depth if n==3 else 4-depth))
    else:
        must(5<=width<=8 and calibration,'wide condition')
        parents=[calibration]
        proof=slug(calibration)+'_stage'
        a=read(e/'核验'/(proof+'.json'))
        must(a['gate']==g and a['kind']==0 and a['extend']and a['source']==sha(e/'核验'/(calibration+'_report.json')),'calibrated')
        inputs.append(proof)
        if width>6:
            must(previous and read(e/'核验'/('cache%d_confirm26_check.json'%width))['accepted'],'sequential placement must be eligible')
            inputs.append('cache%d_confirm26_check'%width)
            prior=slug(previous)+'_stage';q=read(e/'核验'/(prior+'.json'))
            must(q['kind']==width-1 and q['extend']and q['gate']==g,'higher exposure')
            parents.append(previous);inputs.append(prior)
        for c in ('hero','tree'):
            for t in (1,3):
                b=envelope(parents,cell(c,3,t))
                must(any(x['slots']==4 for x in b['samples'])and len(b['samples'])>=4,'same title evidence')
                support.append(b)
        for c,t in [('hero',1),('tree',3),('tree',1),('hero',3),('hero',3),('tree',1),('tree',3),('hero',1)]:
            rows.append(cell(c,width,t if width%2==0 else 4-t))
    register(name,rows,until,'Same game, controls and CPU placement in a shared cache group, compare the full title admission schedule. Select only if both traces fully match, all exits and memory checks hold, >=5% cold improvement in both scenes and no material active regression (>12%). Keep wait time and active throughput separate. No activation on outcome tests.',
        previous=inputs,envelopes=support)
    save(e/'work'/(name+'.launch.json'),dict(source=sha(e/'work'/(name+'.json')),loader=sha(Path(__file__)),generation=g,
       width=width,utc=stamp(),method='Within workload, two cold launches of each setting in balanced order. At calibration combine ratios across widths after checking both independently.'))
def audit(name):
    e=envroot('SKUL_EVIDENCE');g=generator();f=e/'核验'/(slug(name)+'_report.json')
    freeze=e/'work'/(name+'.launch.json');meta=read(freeze)
    a=read(f);width=meta['width'];v=read(e/'work'/(name+'.json'))
    must(meta['generation']==g and meta['source']==a['protocol']==sha(e/'work'/(name+'.json'))and
        sha(Path(__file__))==meta['loader']and v['methods']==methods()and a['method']==sha(here/'engine_sets.py'),'version')
    reports=[];valid=a['approved_for_comparison'];classes=defaultdict(list)
    for r in a['runs']:
        t=r['signature']['depth'];c=r['profile'];n=r['width']
        must(r['signature']==signature(cell(c,n,t))and n in ((3,4)if not width else (width,)),'work')
        classes[c,n].append(r)
    for (c,n),trials in sorted(classes.items()):
        ds=[r['signature']['depth']for r in trials]
        must(ds in ([1,3,3,1],[3,1,1,3]),'ordering')
        eligible=a['cases'][c]['all_matched'] and a['cases'][c]['complete'];ratios={}
        if eligible:
            for k in ('rate','cold','p99','cpu_per10k','peak','aggregate_peak','overlap'):
                x={t:geometric_mean(r['measurements'][k]for r in trials if r['signature']['depth']==t)for t in (1,3)}
                ratios[k]=dict(sequential=x[1],overlap=x[3],ratio=x[3]/x[1])
        reports.append(dict(case=c,width=n,eligible=eligible,ratios=ratios))
        print('MEASURED',c,n,eligible,{k:round(v['ratio'],4)for k,v in ratios.items()})
    must(len(reports)==(4 if not width else 2),'classes')
    choice={}
    if valid:
        for c in ('tree','hero'):
            overall={k:geometric_mean(v['ratios'][k]['ratio']for v in reports if v['case']==c)for k in ('rate','cold')}
            choice[c]=dict(**overall,eligible=overall['cold']>=1.05 and overall['rate']>=.88)
    go=bool(valid and all(x['eligible']for x in choice.values()))
    save(e/'核验'/(name+'_stage.json'),dict(gate=g,kind=width,source=sha(f),plan=sha(freeze),review=sha(Path(__file__)),
           analyses=reports,extend=go,results=choice,limitations='Including initialization. The gameplay part has the same workload but can run at a different rate while the scheduler or CPU temperature varies.'))
    print('ELIGIBLE',go,choice)
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],int(sys.argv[3]),float(sys.argv[4]),*sys.argv[5:])
    else:audit(sys.argv[1])
