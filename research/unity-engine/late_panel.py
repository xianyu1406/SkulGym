"""Independent late-game load and progression observation on a matched ceiling.
No comparison of wins, no restarts of selected cases, no change to game or actor.
"""
from engine_run import *
from journal_trial import options
from journal_review import check
from lifecycle_baseline import one as base_read
from progress_cost import cost
from evidence import result
from decision_pass import prepare
from statistics import median
from collections import Counter,defaultdict
from bisect import bisect_right
import gzip

def plan(tag,base,builds,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');src=e/'work'/(slug(base)+'.json');prev=read(src)
    condition=e/'work/confirmation25.json';choice=read(condition)
    must(choice['choice']['material']and choice['choice']['transactions']=='both'and not choice['choice']['index'],'selected profile')
    must(time.time()<until<=time.time()+86400 and len(builds)==2 and builds[0]!=builds[1]and len(prev['jobs'])==4,'explicit extension')
    a,b=[read(d/'builds'/slug(k)/'manifest.json')for k in builds]
    proof=read(e/'核验/rebuild14.json')['comparison']
    must(a['sources']==b['sources']and proof['unexplained']==0 and proof['first']==a['dll']and proof['second']==b['dll']and
        choice['binaries'][builds[0]]==a['dll'],'same source')
    ver={k:sha(d/'builds'/k/'bin/SkulGym.dll')for k in builds};jobs=[];roles={}
    for i,program in enumerate([*builds,*builds[::-1]]):
        cmd=prev['jobs'][i];k=slug(f'{tag}_{i}')
        must(cmd[cmd.index('--case')+1]=='castle'and cmd[cmd.index('--frames')+1]=='288000'and cmd[cmd.index('--batch')+1]=='960','same budget')
        row=[k,'--case','castle','--build',program,'--threads','1','--mode','auto','--batch','960','--frames','288000',
             '--extra',json.dumps(options('both'),separators=(',',':'))]
        jobs.append(row);roles[k]=program
    data=dict(issued=stamp(),until=until,versions=ver,jobs=jobs,roles=roles,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),
       guard=sha(here/'resources.py'),design=prev['design'],registered_base=sha(src),comparison=base,selection=sha(condition),
       audit={k:sha(here/k)for k in ('late_panel.py','journal_review.py','lifecycle_baseline.py','decision_pass.py','progress_cost.py',
             'service_review.py','journal_trial.py','session_health.py','split_review.py')},
       purpose='Exploratory extension after the first extended original control reached the fifth chapter. Four selected launches with matching per-run control ceiling. Measure first observed chapter 3 and 4, active time, memory, CPU, program identity and guard issues. Retain non-reach, natural termination, exception exposure and independent build use. Do not compare task success, tune the actor or replace early exits.')
    save(e/'work'/(slug(tag)+'.json'),data)
    print('REGISTERED',len(jobs),sum(int(c[c.index('--frames')+1])for c in jobs))
def track(home):
    p=home/'slot01';m=read(home/'manifest.json');root=p/'sample-000'if m['options']['extra'].get('LAB_WARM')=='1'else p
    r=read(p/'e000/result.json');b=read(p/'e000/batches.json');latest=read(p/'e000/latest.json')
    must(b[-1][0]==r['frames']==latest['frame'],'last frame')
    checkpoints=[(0,0.)];last=0
    for i,n,t,*_ in b:
        must(last+n==i and t>checkpoints[-1][1],'clock')
        checkpoints.append((i,t));last=i
    turns=[i for i,_ in checkpoints];seconds=dict(checkpoints)
    def chapter(s):
        return int(s[-1])if s in ('Chapter1','Chapter2','Chapter3','Chapter4','Chapter5')else 0
    points=[]
    for v,room,area,name in r['rooms']:
        must(v in seconds,'segment')
        if chapter(area):points.append((v,chapter(area),seconds[v],seconds[v],'explicit'))
    snap=root/'states.jsonl.gz'
    if snap.exists():
        previous=-1;step=0
        with gzip.open(snap,'rb')as f:
            for line in f:
                if not line.strip():continue
                obs=json.loads(line);level=chapter(obs.get('chapter',''));i=obs['frame']
                must(previous<=i<=r['frames'],'sample order');previous=i
                if not level:continue
                # The snapshot precedes the corresponding action. Bracket it by the completed
                # preceding batch and the next response; never assign synthetic frame times.
                pos=bisect_right(turns,i)
                if pos==len(turns):continue
                points.append((i,level,checkpoints[pos-1][1],checkpoints[pos][1],'sample'))
    times={}
    for j in range(2,6):
        match=[r0 for r0 in points if r0[1]==j]
        bound=None
        if match:
            first=min(match,key=lambda a:(a[0],a[3]))
            before=max((x[2]for x in points if x[0]<first[0]and x[1]<j),default=0.)
            must(before<=first[3],'non-monotone progress')
            bound=dict(first=first[0],read=first[-1],lower=before,upper=first[3],setup=r['startup']+r['reset'])
        times[str(j)]=dict(explicit=cost(r['rooms'],b,j),combined=bound)
    return dict(times=times,batch=sha(p/'e000/batches.json'),observations=sha(snap)if snap.exists()else None)
def account(home,program):
    s=read(home/'manifest.json');p=home/'slot01';q=read(p/'admission.json');f=read(p/'e000/result.json')
    must(q['dll']==program and s['options']['frames']==288000 and s['options']['batch']==960 and
       s['options']['mode']=='auto'and s['options']['slots']==s['options']['repeats']==1,'controller')
    safety=read(home/'safety.json');must(safety['no_clients']and safety['original_binaries_unchanged']and safety['save_unchanged'],'safety')
    z=base_read(home.parent.parent,home.name)
    old=z['unmodified']
    r=result(home);re=prepare(p,check_meter=not old)
    measurement=None if old else check(home,'both',program)
    inventory=track(home);res=r['resource']
    problems=dict(raw_input=sum(re['issues'].values()),align=sum((re['alignment']or{}).values()),
       pressure=res['pressure'],faults=len(safety['faults']),terminal=int(not re['terminal_connected']),candidate=0 if not measurement else sum(measurement['issues'].values()))
    return dict(tag=home.name,unmodified=old,threads=s['options']['threads'],program=q['dll'],start=sha(p/'start.json'),status=problems,
       n=f['frames'],wall=f['wall'],inclusive=r['wall'],terminal=f['terminal'],room=f['endpoint']['room'],chapter=f['endpoint']['chapter'],
       milestones=inventory,usable=re['live']['fighting']['n'],cpu=f['process_cpu'],peak=res['peak_private']['1'],resource=res['minimum'],
       errors=z['summary'],chest=z['chest'],earlier_discard=z['before_later_stage'],invoice=measurement,
       ledger=re['ledger'],controls=re['control_path'])
def aggregate(rows):
    n=len(rows);steps=sum(z['n']for z in rows);wall=sum(z['wall']for z in rows);total=sum(z['inclusive']for z in rows)
    good=sum(x['usable']for x in rows)
    x=dict(n=n,controls=steps,active=wall,outer=total,rate=steps/wall,combat=good/wall,cold=steps/total,outer_combat=good/total,
        peak=max(z['peak']for z in rows),cpu10k=sum(z['cpu']for z in rows)*1e4/steps,
        terminal=Counter(z['terminal']for z in rows),pressure=[q['tag']for q in rows if any(q['status'].values())],
        chest=sum(z['chest']for z in rows),then_later_stage=sum(z['earlier_discard']for z in rows))
    stages={}
    for k in ('2','3','4','5'):
        blocks=[q['milestones']['times'][k]['combined']for q in rows];use=[q for q in blocks if q is not None]
        stages[k]=dict(reached=len(use),median_if_all=None if len(use)<n else
            dict(controls=median(q['first']for q in use),active=[median(q[z]for q in use)for z in ('lower','upper')],
                 with_setup=[median(q[z]+q['setup']for q in use)for z in ('lower','upper')]))
    x['stages']=stages
    return x
def review(tag,out):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(tag)+'.json');p=read(f);base=e/'work'/(p['comparison']+'.json');original=read(base)
    must(sha(base)==p['registered_base']and all(sha(here/k)==z for k,z in p['audit'].items()),'registration')
    target=read(e/'基准/design02.json')['cases']['castle']
    data=[];parts=defaultdict(list)
    for source in [original,p]:
        for cmd in source['jobs']:
            h=e/'实验'/slug(cmd[0])
            must(read(h/'manifest.json')['case']==target,'actual starting condition')
            code=original['binary']if source is original else p['versions'][p['roles'][h.name]]
            q=account(h,code)
            name='old_default'if q['unmodified']and not q['threads']else'old_one'if q['unmodified']else'candidate'
            data.append(q);parts[name].append(q)
            print(h.name,q['n'],q['terminal'],q['room'],q['milestones']['times']['3']['combined'],q['chest'],q['status'],flush=True)
    must(len(data)==8 and len({r['start']for r in data})==1,'coverage')
    groups={k:aggregate(v)for k,v in parts.items()}
    save(e/'核验'/(slug(out)+'.json'),dict(script=sha(Path(__file__)),registered=sha(f),rows=data,groups=groups,
        scope='Post hoc, noninterleaved launches, one normal castle condition, equal maximum but variable actual exposure. Stage timing comes from explicit transitions and sparse snapshots. These bounds are not confidence intervals. No generalization, winning, optimality or population inference.'))
    print('LATE',[(k,s['controls'],round(s['rate'],2),s['pressure'])for k,s in groups.items()])
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],sys.argv[3],sys.argv[4:6],float(sys.argv[6]))
    else:review(*sys.argv[1:3])
