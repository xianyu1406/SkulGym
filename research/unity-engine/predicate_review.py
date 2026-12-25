"""Read application-level query repeats without equating them with game restarts or task scores."""
from engine_run import *
from predicate_trial import treatment
from decision_pass import prepare
from service_review import service
from time_review import Trace
from split_review import delivery
from session_health import lane
from collections import Counter,defaultdict
import csv,numpy as np

def pair_checks(records,mode):
    grouped=defaultdict(list);c=Counter();failures=[];stats=defaultdict(Counter);windows=[]
    for v in records:
        k=v['index'];grouped[k].append(v)
        label={0:'native',1:'checked',2:'memo'}[v['arm']]
        z=stats[label];z.update({key:v[key]for key in ('calls','ticks','collections','hits','checked','incorrect','added','overflow')})
        z['seconds']+=v['ticks']/v['frequency'];z['events']+=1
        if v['incorrect']or not v['random']or not v['matches']:failures.append([k,'value or random state'])
        if v['arm']==1 and v['hits']!=v['checked']:failures.append([k,'missing check'])
        if v['arm']==0 and (v['hits']or v['added']):failures.append([k,'baseline reuse'])
        if v['arm']in (1,2)and v['hits']+v['added']+v['overflow']!=v['calls']:failures.append([k,'call totals'])
    must(sorted(grouped)==list(range(len(grouped))),'event index')
    for i,items in grouped.items():
        order=([0,2,2,0]if i%2==0 else[2,0,0,2])if mode=='paired'else[{'audit':1,'native':0,'memo':2}[mode]]
        must([x['round']for x in items]==list(range(len(order)))and order==[x['arm']for x in items],'assigned call sequence')
        if len({(v['contexts'],v['competitors'],v['bits'],v['frame'],v['calls'])for v in items})!=1:failures.append([i,'cross-call mismatch'])
        if items[0]['contexts']>0:c['with_contexts']+=1
        if mode=='paired':
            x,y=[[v['ticks']/v['frequency']for v in items if v['arm']==a]for a in (0,2)]
            windows.append(dict(index=i,frame=items[0]['frame'],native_ms=statistics.mean(x)*1000,memo_ms=statistics.mean(y)*1000,
                ratio=statistics.geometric_mean(y)/statistics.geometric_mean(x)if min(x+y)>0 else None))
    c['calls']=len(grouped)
    return dict(counts=c,invalid=failures,by_mode=stats,paired=windows)
def collect(home,mode,program):
    h=home/'slot01';t=Trace(h);u=prepare(h);s,_=service(home)
    must(s['programs']==[program]and t.spec['options']['extra']==treatment(mode)and s['callback_count']==t.num and
         not t.facts()['checks']['proposed_diff'],'actor and study identity')
    path=h/'budget.tsv';estimates=[];logs=[]
    with path.open(encoding='utf-8-sig')as f:
        for row in csv.DictReader(f,delimiter='\t'):
            v={k:x if k in ('bits','event')else int(x)for k,x in row.items()}
            must(0<=v['frame']<t.num and v['frequency']==t.frequency and v['ticks']>=0,'event chronology')
            if v['event']=='journal':logs.append(v)
            elif v['event']=='estimate':estimates.append(v)
            else:raise ValueError('event')
    check=pair_checks(estimates,mode);d=delivery(t)
    book=t.recording/'decisions.jsonl'
    logrows=[json.loads(line)for line in book.read_bytes().splitlines() if line.strip()]if book.exists()else[]
    must([v['frame']for v in logs]==[r['frame']for r in logrows],'journal coverage')
    health=lane(h,1,False)
    flags=dict(pressure=s['resources']['pressure'],delivery=any(q for k,q in d.items()if not k.startswith('raw_')),
        queries=s['sentinels']['query_faults'],action=not u['terminal_connected']or any(u['issues'].values())or any(u['alignment'].values()),
        no_progress=health['metrics']['stalled'],typing=health['metrics']['type_fault'],cache=len(check['invalid']))
    log_seconds=[v['ticks']/v['frequency']for v in logs]
    moments=t('core')/1e6;active=set(v['frame']for v in estimates);writing=set(v['frame']for v in logs)
    tail=[dict(i=int(i),ms=float(moments[i]*1000),pool=i in active,file=i in writing)for i in np.flatnonzero(moments>.1)]
    return dict(tag=home.name,mode=mode,actual=t.num,terminal=t.end['terminal'],active_seconds=s['wall_active'],
        core_seconds=float(moments.sum()),slow=tail,worst_ms=float(moments.max()*1000),cpu=s['active_cpu_10k'],rate=s['effective_active_hz'],
        inclusive=s['inclusive_hz'],p99=s['pacing_us']['p99'],combat_hz=u['rate']['fighting'],private=s['resources']['peak_private']['1'],
        log=dict(seconds=sum(log_seconds),maximum_ms=1000*max(log_seconds,default=0),events=len(log_seconds),
                 above_100ms=sum(q>.1 for q in log_seconds),written=sha(book)if book.exists()else None),
        issues=flags,recordings=health['types'],inputs=u['control_path'],source=sha(path),meter=sha(h/'meter-000.f64'),
        estimates=estimates,**check)
def summarize(values,phase):
    counts=Counter();groups=defaultdict(Counter);ledger=Counter();observed=Counter();fails=[];windows=[];calls=[]
    for r in values:
        counts['inputs']+=r['actual'];counts['active']+=r['active_seconds'];counts['core']+=r['core_seconds'];counts['starts']+=1
        counts['scored']+=r['counts'].get('with_contexts',0)
        windows.extend(r['paired']);calls.append(r['counts']['calls'])
        for k,z in r['by_mode'].items():groups[k].update(z)
        if any(r['issues'].values()):fails.append(r['tag'])
        for m in r['slow']:observed['estimate'if m['pool']else'write'if m['file']else'other']+=1
        ledger.update({k:r['log'][k]for k in ('seconds','events','above_100ms')})
    may=not fails and bool(calls)and min(calls)>0 and counts['scored']>0
    if phase=='audit':may=may and groups['checked']['checked']>0
    elif phase=='paired':
        may=may and len(windows)>0 and all(v['ratio']is not None for v in windows)and groups['memo']['hits']>0 and groups['memo']['seconds']<groups['native']['seconds']
    else:may=False
    return dict(totals=counts,by_mode=groups,journal=ledger,slow=observed,failures=fails,paired=windows,may_proceed=bool(may))
def review(tag,name):
    e=envroot('SKUL_EVIDENCE');q=e/'work'/(slug(tag)+'.json');p=read(q)
    must(all(sha(here/key)==v for key,v in p['audit'].items()),'registry')
    rows=[];program=next(iter(p['versions'].values()))
    for cmd in p['jobs']:
        h=e/'实验'/slug(cmd[0]);r=collect(h,p['roles'][cmd[0]],program);rows.append(r)
        print(cmd[0],r['actual'],r['terminal'],r['counts'],round(r['worst_ms'],2),r['issues'])
    v=summarize(rows,p['phase'])
    save(e/'核验'/(slug(name)+'.json'),dict(analysis=sha(Path(__file__)),protocol=sha(q),binary=program,phase=p['phase'],rows=rows,**v,
         scope='One ordinary start repeated. Per-call timings share inputs and process state. Journal times include final string creation and opening and closing a file. Experimental only.'))
    print('CLOSED',dict(v['totals']),dict(v['slow']),dict(v['journal']),v['failures'],v['may_proceed'])
if __name__=='__main__':review(*sys.argv[1:3])
