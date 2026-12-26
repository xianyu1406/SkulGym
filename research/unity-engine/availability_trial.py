"""Prospective challenge at an observed state boundary, using new private engine starts.
The live policy is not modified. Both interventions are isolated fixed-input replays.
"""
from engine_run import *
from journal_trial import options
from dash_study import ledger,DASH
from dash_effect import digest_pair,matches
from time_review import Trace
from evidence import readrows
from fidelity import tapetest
from split_review import delivery
from decision_pass import expose,strict_int
from service_review import service
from cadence_panel import seeds_from
from session_health import lane
from itertools import islice
from collections import Counter,defaultdict
import numpy as np,random,gzip

N=2400
def methods():
    return {name:sha(here/name)for name in ['availability_trial.py','dash_study.py','dash_effect.py','prefix_gate.py',
       'decision_pass.py','journal_trial.py','split_review.py','service_review.py','evidence.py','fidelity.py','session_health.py']}
def header(tag,program,panel,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');b=d/'builds'/slug(program)
    must(time.time()<until<=time.time()+86400 and not(e/'work'/(slug(tag)+'.json')).exists(),'finite assignment')
    verified=read(e/'核验/rebuild14.json')['comparison']
    must(verified['second']==sha(b/'bin/SkulGym.dll')and verified['unexplained']==0,'studied actor')
    return dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
        design=sha(e/'基准/design02.json'),panel=panel,extra_design=sha(e/'基准'/(slug(panel)+'.panel.json')),
        versions={program:verified['second']},audit=methods(),jobs=[],roles={},input_sha={})
def config():return dict(options('both'),LAB_JSON='1')
def job(label,case,panel,program,n,path=None):
    cmd=[slug(label),'--case',slug(case),'--panel',slug(panel),'--threads','1','--build',slug(program),
         '--mode','full'if path else'auto','--frames',str(n),'--batch','960','--extra',json.dumps(config(),separators=(',',':'))]
    if path:cmd+=['--tape',str(path)]
    return cmd
def reserve(tag,panel,program,excluded,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');base=e/'基准'
    root=base/(slug(panel)+'.panel.json');initial=read(base/'design02.json')
    must(not root.exists()and not(e/'work'/(slug(tag)+'.json')).exists(),'new identifiers')
    prior=set(excluded)|set(seeds_from(initial))
    for k in base.glob('*.panel.json'):prior.update(seeds_from(read(k)))
    count=len(prior);rng=random.Random('Availability boundary challenge on ten held-out starts')
    sys.path.insert(0,str(d/'stage9b'))
    from pilot.config import RunConfig
    from pilot.options import choose_tech
    order=[];conditions={};details={}
    for level in range(1,6):
        for i,mirror in enumerate((-1,level*2-1)):
            k=slug(f'{panel}_{level}_{i}');trait='none'if (level+i)%2==0 else'full'
            seed=rng.randrange(1,2**30);must(seed not in prior,'seed collision');prior.add(seed)
            s=RunConfig(difficulty='normal'if mirror<0 else'dm'+str(mirror),traits=trait,chapter=level,start='boss',
                 skip_story=False,fps=0,cleared_through=None if mirror<0 else mirror-1)
            req=s.payload(seed);req['techMask']=choose_tech('all',mirror,'auto',req['clearedThrough']if mirror>=0 else None)
            conditions[k]=dict(type='boss',request=req,practice=True,wallet=dict(darkQuartz=0,unlocked=[],previous=None))
            order.append(k);w=['idle','before','ready'];rng.shuffle(w)
            details[k]=dict(stage=level,mirror=mirror,traits=trait,sequence=w+w[::-1])
    rng.shuffle(order)
    question='At an unavailable-to-ready edge observed with raw cooldown zero on both sides, does a dash press produce a Dash action on the next recorded state? Use the first opportunity per start in the pre-registered scan. Compare a single added bit just before or on the edge, and unchanged commands, each twice, also test the first three observations. Do not select by damage. Preserve any disagreement.'
    save(root,dict(issued=stamp(),kind='engineering-prefix',basis=sha(base/'design02.json'),controller=initial['program'],excluded=count,
       cases=conditions,order=order,metadata=details,scope=question,code=methods()))
    data=header(tag,program,panel,until)
    for j,key in enumerate(order):
        label=slug(tag+'_'+str(j));data['roles'][label]='source';data['jobs'].append(job(label,key,panel,program,N))
    data.update(purpose=question)
    save(e/'work'/(tag+'.json'),data);print('RESERVED',count,len(data['jobs']),sha(root))
def pick(ready,eligible,cooldown,action,keys):
    n=len(keys)
    must(all(len(v)==n for v in (ready,eligible,cooldown,action)),'sensor shapes')
    found=[]
    for j0 in np.flatnonzero(ready&eligible):
        j=int(j0)
        if j<31 or j+4>n or ready[j-1]or not eligible[j-1]:continue
        if cooldown[j]!=0 or cooldown[j-1]!=0 or action[j]==1 or action[j-1]==1:continue
        if np.any(keys[j-2:j+4]&DASH):continue
        found.append(j)
    return found
def modify(raw,j,role):
    must(role in ('idle','before','ready')and 31<=j<=len(raw)-4 and not np.any(raw[j-2:j+4]&DASH),'isolated press')
    v=np.copy(raw)
    if role!='idle':v[j-int(role=='before')]|=DASH
    return v
def observe(t,program):
    q,_=service(t.slot.parent);d=delivery(t);l=lane(t.slot,1,False)
    must(q['programs']==[program]and q['callback_count']==t.num and t.spec['options']['extra']==config()and t.witness.is_file(),'traces')
    meta=ledger(t);must(np.array_equal(meta['sent'],t('proposed')),'controller proposal')
    faults=dict(inputs=sum(v for k,v in d.items()if not k.startswith('raw_')),pressure=q['resources']['pressure'],
        queries=q['sentinels']['query_faults'],stalled=l['metrics']['stalled'],dialogue=l['metrics']['type_fault'])
    return dict(program=program,flags=faults,inputs=t.num,terminal=t.end['terminal'],raw=sha(t.witness),
       meter=sha(t.slot/'meter-000.f64'),actions=sha(t.recording/'actions.bin'),log=l['version'],exceptions=l['types'])
def generate(source,tag,until):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(source)+'.json');v=read(p)
    name=next(iter(v['versions']));record=e/'基准'/(v['panel']+'.panel.json')
    must(v['extra_design']==sha(record)and v['audit']==methods(),'registration')
    spec=read(record);data=header(tag,name,v['panel'],until);g={}
    directory=e/'work'/(tag+'-bits');directory.mkdir()
    for i,c in enumerate(v['jobs']):
        h=e/'实验'/c[0]/'slot01';t=Trace(h);key=spec['order'][i]
        must(t.spec['case']==spec['cases'][key]and t.end['mode']=='auto'and not t.facts()['checks']['proposed_diff'],'natural source')
        r=g[key]=dict(label=c[0],proof=observe(t,v['versions'][name]),events=0,assignments=[])
        m=ledger(t);values=strict_int(t('mask'))
        found=pick((strict_int(m['ready'])&1)!=0,expose(strict_int(m['live']))['fighting'],t('cooldown'),strict_int(m['action']),values)
        r['events']=len(found)
        if not found or any(r['proof']['flags'].values()):continue
        j=found[0];area=list(islice(readrows(t.witness),j-1,j+1))
        must([q['frame']for q in area]==[j-1,j]and [q['dashReady']for q in area]==[False,True]and all(q['dashCd']==0 for q in area),'native boundary')
        r['edge']=j;r['pre_action']=[q['actionType']for q in area]
        files={}
        for role in ('idle','before','ready'):
            file=directory/(key+'_'+role+'.bin')
            with file.open('xb')as out:out.write(modify(values[:j+4].astype('<i4'),j,role).tobytes())
            files[role]=file
        for k,role in enumerate(spec['metadata'][key]['sequence']):
            label=slug(f'{tag}_{i}_{k}');r['assignments'].append(label)
            data['roles'][label]=role;data['jobs'].append(job(label,key,v['panel'],name,j+4,files[role]));data['input_sha'][label]=sha(files[role])
    data.update(parent=sha(p),purpose=v['purpose'],selection=g,summary_only=not data['jobs'])
    save(e/'work'/(tag+'.json'),data);print('ASSIGNED',len(data['jobs']),[(k,z.get('edge'))for k,z in g.items()])
def state(t,i):
    a=list(islice(readrows(t.witness),i,i+4))
    if len(a)<4:return None
    must([x['frame']for x in a]==list(range(i,i+4)),'window')
    return dict(tick=i,ready=a[0]['dashReady'],cooldown=a[0]['dashCd'],prior=a[0]['actionType'],edge=bool(int(t('pressed')[i])&DASH),
       action=[q['actionType']for q in a[1:]],evasion=[q['evasion']if q['hasEvasion']else None for q in a[1:]],
       next_dash=a[1]['actionType']=='Dash',within_three=any(q['actionType']=='Dash'for q in a[1:]))
def examine(source,tag,out):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(tag)+'.json');p=read(f);q=e/'work'/(slug(source)+'.json')
    root=e/'基准'/(p['panel']+'.panel.json');spec=read(root)
    must(sha(q)==p['parent']and sha(root)==p['extra_design']and methods()==p['audit']==read(q)['audit'],'study identity')
    assignments={j[0]:j for j in p['jobs']};selected=p['selection'];program=next(iter(p['versions'].values()))
    must(list(assignments)==[z for k in spec['order']for z in selected[k]['assignments']],'all assigned')
    results={};totals=Counter()
    for k in spec['order']:
        s=selected[k];totals['origins']+=1
        if not s['assignments']:continue
        totals['eligible']+=1
        t=Trace(e/'实验'/s['label']/'slot01');j=s['edge']
        must(observe(t,program)==s['proof'],'source drift')
        roles=spec['metadata'][k]['sequence']
        raw=t('mask')[:j+4].astype('<i4');g=defaultdict(list);data={};pairs={};flags=[]
        for role,label in zip(roles,s['assignments'],strict=True):
            cmd=assignments[label];file=Path(cmd[cmd.index('--tape')+1]);v=Trace(e/'实验'/label/'slot01')
            must(file.is_relative_to(e/'work')and p['roles'][label]==role and sha(file)==p['input_sha'][label]and file.read_bytes()==modify(raw,j,role).tobytes(),'one control')
            must(v.spec['case']==t.spec['case']and v.end['mode']=='full','same case')
            tapetest(v,file)
            r=data[label]=observe(v,program);g[role].append(v)
            index=j-1 if role=='before'else j
            a=r['comparison']=digest_pair(t,v,min(v.num,j+4 if role=='idle'else index+1))
            r['state']=state(v,index)
            if any(r['flags'].values()):flags.append(label+'/operation')
            if not matches(a,j+4 if role=='idle'else index+1,role!='idle'):flags.append(label+'/prefix')
            if not r['state'] or r['state']['edge']!=(role!='idle')or r['state']['ready']!=(role!='before')or r['state']['cooldown']!=0:flags.append(label+'/intervention')
        for role,arr in g.items():
            a=pairs[role]=digest_pair(arr[0],arr[1],min(arr[0].num,arr[1].num))
            if not matches(a,j+4):flags.append(role+'/replica')
        idle=state(g['idle'][0],j-1)
        if not idle or idle['within_three']or state(g['idle'][0],j)['within_three']:flags.append('unprovoked')
        results[k]=dict(states={role:state(z[0],j-int(role=='before'))for role,z in g.items()},runs=data,pairs=pairs,issues=flags)
        if flags:print(k,'review',flags);continue
        totals['matched']+=1
        for role in ('before','ready'):
            item=results[k]['states'][role]
            for metric in ('next_dash','within_three'):
                real=item[metric];totals[role+'_'+metric]+=int(real)
                totals['cooldown_errors_'+metric]+=int(real!=(item['cooldown']==0))
                totals['ready_errors_'+metric]+=int(real!=item['ready'])
                totals['comparisons_'+metric]+=1
        print(k,{r:results[k]['states'][r]['action']for r in ('before','ready')})
    save(e/'核验'/(slug(out)+'.json'),dict(protocol=sha(f),program=sha(Path(__file__)),selection=selected,profiles=spec['metadata'],results=results,
        totals=totals,scope='Conditional on an observed availability transition at zero cooldown with a strictly reproducible prefix. Outcomes are paired within a transition. No inference about the population frequency or whether moving or adding a dash is beneficial.'))
    print('CONFIRMED',dict(totals))
if __name__=='__main__':
    a=sys.argv
    if a[1]=='generate':generate(a[2],a[3],float(a[4]))
    else:examine(*a[1:4])
