"""Isolated admission-order experiment. Only changes title scheduling limits and the gap.
The actual worker-count flag, game, resource checks, clock and IPC remain unmodified.
"""
from engine_run import *
def variant(name,s):
    if name=='staggered_boot.py':
        a="depth in (1,2)and ((depth==1 and gap==0)or(depth==2 and 1.25<=gap<=4.0))"
        must(s.count(a)==1,'expected gate')
        s=s.replace(a,"depth in (1,2,3)and ((depth==1 and gap==0)or(depth==2 and 1.25<=gap<=4.0)or(depth==3 and gap in (.65,1.25)))")
    if name=='engine_bench.py':
        token="1.25 if r['depth']==2 else 0."
        must(s.count(token)==2 and s.count('depth in (1,2)')==1,'gate configuration')
        s=s.replace(token,"r.get('separation',1.25 if r['depth']>=2 else 0.)").replace('depth in (1,2)','depth in (1,2,3)')
    return s
def prepare(key):
    d=envroot('SKUL_LAB');folder=d/'temp'/slug(key)
    must(not folder.exists()and folder.resolve()==folder and folder.parent==d/'temp','fresh control copy')
    folder.mkdir();files={};changed=set()
    for p in [*sorted(here.glob('*.py')),here/'research-profile.json']:
        if p.name.startswith('test_'):continue
        u=p.read_text(encoding='utf-8-sig');v=variant(p.name,u);target=folder/p.name
        if u==v:shutil.copyfile(p,target)
        else:
            changed.add(p.name);compile(v,p.name,'exec')
            target.write_text(v,encoding='utf8',newline='\n')
        files[p.name]=[sha(p),sha(target)]
    must(changed=={'engine_bench.py','staggered_boot.py'},'scope')
    save(folder/'generation.json',dict(code=sha(Path(__file__)),changes=sorted(changed),source=files))
    print('ISOLATED',len(files),sorted(changed))
def profile(n,option):
    from engine_bench import condition
    must(n in range(3,9)and option in ('pair','three','close'),'phase dimensions')
    k=condition('tree',build='pureclock26',depth=2 if option=='pair'else 3)
    return dict(k,slots=n,separation=.65 if option=='close'else 1.25)
def plan(key,phase,until):
    from engine_bench import register,cross,signature
    from engine_sets import envelope
    e=envroot('SKUL_EVIDENCE');folder=here
    file=folder/'generation.json';v=read(file)
    must(v['code']==sha(Path(__file__))and all(sha(folder/k)==q[1]for k,q in v['source'].items()),'clean generated folder')
    previous=['raw_boot26_report','pipelined26_report','lanes78_26']
    env=[];rows=[]
    if phase in ('parallel','gap'):
        a,b=('pair','three')if phase=='parallel'else('three','close')
        if phase=='gap':
            prev='title_parallel26_report';p=read(e/'核验'/(prev+'.json'))
            must(p['approved_for_comparison'],'preceding window');previous.append(prev)
        for n in (3,4):
            t=profile(n,a);u=profile(n,b)
            rows+=cross(t,u)if n==3 else cross(u,t)
    elif phase=='larger':
        for z in ('title_parallel26_report','title_gap26_report'):
            must(read(e/'核验'/(z+'.json'))['approved_for_comparison'],'clock evidence')
            previous.append(z)
        # Select only after real whole-cohort time and cost at the same widths.
        p=read(e/'核验/title_gap26_report.json')
        groups={'close':[],'three':[]}
        for q in p['groups']:
            k='close'if q['signature']['separation']==.65 else'three'
            groups[k].append(q['metrics']['cold'])
        must(all(len(x)==2 for x in groups.values()),'balanced')
        method=max(groups,key=lambda k:statistics.geometric_mean(groups[k]))
        env=[envelope(['title_gap26'],profile(3,method))]
        rows=[profile(n,method)for n in (5,6,7,7,6,5)]
    else:raise ValueError('study')
    register(key,rows,until,'Raw Unity fixed-input title wait. '+phase+'. Keep all admission checks and at most one outstanding spawn. The signed original in-game workload and active clock are identical.',previous=previous,envelopes=env)
if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare(sys.argv[2])
    elif sys.argv[1]=='plan':plan(sys.argv[2],sys.argv[3],float(sys.argv[4]))
    else:raise ValueError('command')
