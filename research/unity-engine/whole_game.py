"""Compare controller speed, exposure, stage arrival and corroborated real endings separately."""
from real_capacity_review import *
from event_receipts import classify
from session_health import lane as log_summary
from collections import Counter
from bisect import bisect_right
import gzip,re

def register(key,until,previous,setting='current',frames=480000):
    e=envroot('SKUL_EVIDENCE')
    must(setting in ('current','compact','sparse')and 288000<=frames<=576000,'size')
    proof=read(e/'核验'/(slug(previous)+'.json'))
    must(proof['verified']and not proof['problems'],'screening')
    rows=[]
    for i,base in enumerate([True,False,False,True]):
        r=unit('%s_%02d'%(key,i),'current'if base else setting,'castle',frames,1,worker=0 if base else 1,
               build='stock'if base else 'financial14')
        r['end_rules']={f:sha(here/f)for f in ('whole_game.py','event_receipts.py','field_scaling.py')}
        rows.append(r)
    form(key,'ABBA cold single real endings, same castle condition, full controller and original story, no speed ranking for early losses',
            rows,until,[previous])
def number(name):
    z=re.fullmatch('(?:Hardmode)?Chapter([1-6])',name or '')
    return int(z[1])if z else 0
def bracket(samples,rooms,batches,extent,stages=range(2,6)):
    frames=[0];wall=[0.];evidence=[]
    for row in batches:
        at,n,elapsed=row[:3]
        must(at==frames[-1]+n and n>0 and elapsed>wall[-1],'batch chronology')
        frames.append(at);wall.append(elapsed)
    must(extent==frames[-1],'last reply')
    for at,room,name,_ in rooms:
        chapter=number(name)
        i=bisect_right(frames,at)-1
        must(frames[i]==at,'entry acknowledgement')
        if chapter:evidence.append((at,chapter,wall[i],wall[i],room,'explicit'))
    last=-1;events=0
    for o in samples:
        at=o['frame'];must(last<=at<=extent,'sample order');last=at;events+=1
        chapter=number(o.get('chapter'))
        if not chapter:continue
        i=bisect_right(frames,at)-1
        # A sample is recorded before an action, bounded by the next completed reply.
        evidence.append((at,chapter,wall[i],wall[min(i+1,len(wall)-1)],o['room'],'sample'))
    milestones={}
    for k in stages:
        matches=[q for q in evidence if q[1]==k]
        if not matches:milestones[str(k)]=None;continue
        first=min(matches,key=lambda r:(r[0],r[3]))
        lower=max((q[2]for q in evidence if q[0]<first[0]and q[1]<k),default=0.)
        must(lower<=first[3],'interval')
        milestones[str(k)]=dict(at=first[0],lower=lower,upper=first[3],room=first[4],source=first[5])
    return dict(events=events,last=last,milestones=milestones)
def summary(path):
    h=Path(path);s=read(h.parent/'manifest.json');m=s['options']
    must(m['mode']=='auto'and m['repeats']==1 and s['case']['type']=='castle'and not s['case']['practice']and
          not s['case']['request']['skipStory'],'autonomous castle')
    p=h/'e000';obs=h/'sample-000'if m['extra'].get('LAB_WARM')=='1'else h
    a=read(p/'entry.json');b=read(p/'latest.json');r=read(p/'result.json')
    checks=read(h/'exit.json');must(checks['exited']and not checks['forced']and checks['removed']and checks['profile_same'],'process')
    must(a['difficulty']==b['difficulty']==s['case']['request']['difficulty']and a['frame']==0 and r['frames']==b['frame']and
         a['traits']==b['traits']==s['case']['request']['traits']and a['seed']==s['case']['request']['seed']and not a['rookie'],'profile')
    stream=obs/'states.jsonl.gz';batches=read(p/'batches.json')
    with gzip.open(stream,'rb')as z:
        v=bracket((json.loads(line)for line in z if line.strip()),r['rooms'],batches,r['frames'])
    must(v['events']>0 and 0<=batches[-1][2]<=r['wall']+.002,'wall boundary')
    native=classify(a,b)if a['difficulty']==-1 else 'out of normal scope'
    log=log_summary(h,1,False)
    problems=[]
    if a['difficulty']==-1 and (native=='needs review'or (native=='observed ending')!=(r['terminal']=='victory')):
        problems.append('normal ending conflict')
    if not log['attributed']or log['metrics']['type_fault']or log['metrics']['stalled']:problems.append('session health')
    if r['terminal']=='death'and b.get('outcome')!='death':problems.append('death flag')
    if b['sensorError']:problems.append('sensor')
    return dict(times=v['milestones'],samples=v['events'],wall=r['wall'],setup=r['startup']+r['reset'],
       frames=r['frames'],terminal=r['terminal'],normal=native,decision=not problems and native=='observed ending',issues=problems,
       last={k:b[k]for k in ('chapter','room','playSeconds','outcome','normalFlag','resultSource','kills','bossKills','hp','taken','damage','gold','bones')},
       seconds=b['playSeconds']-a['playSeconds'],resources=r['process_cpu'],log_events=log['types'],
       files={f:sha(p/f)for f in ('entry.json','latest.json','result.json','batches.json')},observations=sha(stream),
       actions=sha(obs/'actions.bin'),native_log=sha(h/'player.log'))
def estimate(units):
    m=statistics.median;n=len(units);must(n>0,'empty estimates')
    result0=dict(clients=n,controls=sum(z['frames']for z in units),duration=sum(z['wall']for z in units),
                 ends=dict(Counter(a['terminal']for a in units)),corroborated=sum(z['decision']for z in units),
                 review=sum(bool(z['issues'])for z in units),time_by_stage={})
    for j in ('2','3','4','5'):
        complete=[z for z in units if z['times'][j]is not None]
        d=dict(reached=len(complete),n=n)
        if len(complete)==n:
            for kind,extra in [('active',False),('with_setup',True)]:
                d[kind]=[m(z['times'][j][side]+(z['setup']if extra else 0)for z in complete)for side in ('lower','upper')]
            d['seen_tick']=m(z['times'][j]['at']for z in complete)
        result0['time_by_stage'][j]=d
    if result0['corroborated']==n:
        result0['all_finished']=dict(wall=m(z['wall']for z in units),game_time=m(z['seconds']for z in units),
          controls=m(z['frames']for z in units),cpu=m(z['resources']for z in units),
          with_setup=m(z['wall']+z['setup']for z in units),peak=max(z['private']for z in units))
    return result0
def ratio(old,new):
    must(old['clients']and new['clients'],'groups')
    comparison={}
    for j,v in old['time_by_stage'].items():
        w=new['time_by_stage'][j]
        if 'active'not in v or 'active'not in w:continue
        a=v['active'];b=w['active']
        if b[0]<=0:continue
        comparison[j]=dict(old_over_new=[a[0]/b[1],a[1]/b[0]],observed_by_ratio=a[1]/b[1])
    if 'all_finished'in old and 'all_finished'in new:
        a=old['all_finished'];b=new['all_finished']
        comparison['end']={k:dict(old=a[k],new=b[k],old_over_new=a[k]/b[k],change=b[k]/a[k]-1)for k in a if min(a[k],b[k])>0}
        if 'complete_wall'in old and 'complete_wall'in new:
            x,y=old['complete_wall'],new['complete_wall']
            comparison['end']['cold']=dict(old=x,new=y,old_over_new=x/y,change=y/x-1)
    return comparison
def book(key,output):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');s=read(p)
    f=e/'核验'/(key+'_report.json');a=read(f)
    must(a['study']==sha(p)and not a['problems']and len(a['verified'])==len(s['schedule']),'closed allocation')
    units={};groups=defaultdict(list);cold=defaultdict(list);start=None
    for row in s['schedule']:
        must(all(sha(here/k)==v for k,v in row.get('end_rules',{}).items()),'endpoint criteria')
        k=row['label'];h=e/'实验'/k
        rec=p.parent/(key+'-receipts')/(k+'.verified.json');proof=read(rec)
        must(a['verified'][k]==sha(rec)and proof['study']==sha(p)and proof['condition']==row,'receipt')
        enrolled=read(h/'manifest.json')['case']
        if start is None:start=enrolled
        must(enrolled==start and not proof['issues'],'scope drift')
        name='/'.join(str(row[k])for k in ('build','threads','setting','placement','slots'))
        includes=proof['stats']['inclusive'];cold[name].append(includes)
        for i,l in enumerate(proof['lanes']):
            q=summary(h/('slot%02d'%(i+1)))
            must(q['files']['latest.json']==l['latest']and q['frames']==l['timing']['frames']and
                 q['actions']==proof['stats']['rows'][i]['actions'],'unit binding')
            q.update(private=l['private'],version=name,cohort_inclusive=includes)
            units[k+'/'+str(i+1)]=q;groups[name].append(q)
    stats={n:estimate(rows)for n,rows in groups.items()}
    for n,q in stats.items():
        if q['corroborated']==q['clients']and len(cold[n])==q['clients']:q['complete_wall']=statistics.median(cold[n])
    prior=next((q for n,q in stats.items()if n=='stock/0/current/os/1'),None)
    contrasts={k:ratio(prior,q)for k,q in stats.items()if q is not prior}if prior else {}
    save(e/'核验'/(slug(output)+'.json'),dict(spec=sha(p),identities=sha(f),review=sha(Path(__file__)),groups=stats,contrasts=contrasts,units=units,
      notice='Arrival bounds use batch wall times around native observations. No missing suffix is imputed. Endpoint ratios require every run in both arms to reach the ordinary ending and pass evidence checks. Repeated launch variation is not independent seed generalization.'))
    for n,v in stats.items():
        print(n,v['clients'],v['ends'],v['review'],v['corroborated'],v.get('all_finished'),v.get('complete_wall'),
              [(j,x['reached'],[round(a,1)for a in x.get('active',[])])for j,x in v['time_by_stage'].items()])
    if contrasts:print(contrasts)
if __name__=='__main__':book(*sys.argv[1:3])
