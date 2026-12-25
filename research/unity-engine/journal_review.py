"""Audit byte counts on real decisions and estimate two interventions with balanced rotation.
All repeated measurements use one user profile. No claims about new starts or success.
"""
from engine_run import *
from journal_trial import options,sequence
from predicate_review import pair_checks
from service_review import service
from split_review import delivery
from session_health import lane
from decision_pass import prepare
from time_review import Trace
from collections import Counter,defaultdict
from block_review import interval
import csv,numpy as np

def lines(contents,entries,mode,frequency):
    records=contents.splitlines(keepends=True)
    must(len(entries)==len(records),'entry count')
    n=0;times=defaultdict(list)
    for i,(data,start)in enumerate(zip(records,entries,strict=True)):
        n+=len(data);p=json.loads(data)
        must(data.endswith(b'\n')and p['frame']==start['frame']and start['id']==i,'framing or order')
        must(n==start['cumulative']and len(data)==start['bytes']and frequency==start['frequency'],'position')
        for key,present in [('nativeTicks',mode!='stream'),('candidateTicks',mode!='original')]:
            elapsed=start[key];must(elapsed>=0 if present else elapsed==-1,'timer arms')
            if present:times[key].append(elapsed/frequency)
    return dict(n=len(records),bytes=n,seconds={k:sum(x)for k,x in times.items()},
        maximum={k:max(x,default=0)for k,x in times.items()},above100ms={k:sum(t>.1 for t in x) for k,x in times.items()})
def check(home,condition,binary):
    h=home/'slot01';t=Trace(h);s,_=service(home);cfg=options(condition);q=prepare(h);d=delivery(t)
    must(t.spec['options']['extra']==cfg and s['programs']==[binary]and t.num==s['callback_count']and not t.facts()['checks']['proposed_diff'],'actor')
    io=cfg['LAB_ENTRYIO'];reuse=cfg['LAB_PREDICATE'];path=h/'journal.tsv';trace=h/'budget.tsv'
    with path.open(encoding='utf8')as f:
        entries=[{k:int(v)for k,v in line.items()}for line in csv.DictReader(f,delimiter='\t')]
    book=t.recording/'decisions.jsonl';mirror=h/'mirror.jsonl'
    content=book.read_bytes()if book.exists()else b''
    log=lines(content,entries,io,t.frequency)
    different=False
    if io=='audit':
        other=mirror.read_bytes()if mirror.exists()else b''
        different=other!=content
    else:must(not mirror.exists(),'unexpected mirror')
    with trace.open(encoding='utf8')as f:
        data=[{k:x if k in ('event','bits')else int(x)for k,x in v.items()}for v in csv.DictReader(f,delimiter='\t')]
    calls=[v for v in data if v['event']=='estimate'];marks=[v for v in data if v['event']=='journal']
    must([v['frame']for v in marks]==[r['frame']for r in entries]and len(calls)+len(marks)==len(data),'cross-probe journal')
    cache=pair_checks(calls,reuse);health=lane(h,1,False)
    bad=dict(pressure=s['resources']['pressure'],delivery=any(v for k,v in d.items()if not k.startswith('raw_')),
        execution=not q['terminal_connected']or any(q['alignment'].values())or any(q['issues'].values()),timing=bool(cache['invalid']),
        queries=s['sentinels']['query_faults'],stalled=health['metrics']['stalled'],type_error=health['metrics']['type_fault'],different=different)
    return dict(label=home.name,role=condition,frames=t.num,terminal=t.end['terminal'],last_room=t.latest['room'],chapter=t.latest['chapter'],
        wall=s['wall_active'],lifecycle=s['wall_inclusive'],progress=s['logic_speed'],rate=s['effective_active_hz'],inclusive=s['inclusive_hz'],
        combat=q['rate']['fighting'],fighting=q['live']['fighting']['n'],cpu=s['active_cpu_10k'],memory=s['resources']['peak_private']['1'],
        p99=s['pacing_us']['p99'],max_core=float(t('core').max())/1000,slow=int(np.sum(t('core')>100000)),core_s=float(t('core').sum())/1e6,
        cost=cache['by_mode'],transactions=log,appraisal=cache['counts'],issues=bad,raw=health['types'],
        journal=sha(book)if book.exists()else None,copy=sha(mirror)if mirror.exists()else None,IO=sha(path),price=sha(trace),input_proof=q['control_path'])
def quantities(rows):
    calls=Counter();writes=Counter();issues=[]
    for row in rows:
        if any(row['issues'].values()):issues.append(row['label'])
        for name,m in row['cost'].items():
            for k in ['seconds','calls','collections','events','hits','incorrect','overflow']:calls[k]+=m[k]
        for k,x in row['transactions']['seconds'].items():writes[k]+=x
    n=sum(q['frames']for q in rows);w=sum(q['wall']for q in rows);outer=sum(q['lifecycle']for q in rows)
    return dict(n=n,active=w,inclusive_seconds=outer,rate=n/w,inclusive=n/outer,combat=sum(q['fighting']for q in rows)/w,
         inputs_above_100ms=sum(q['slow']for q in rows),max_core_median_ms=statistics.median(q['max_core']for q in rows),
         cpu_10k=sum(q['cpu']*q['frames']for q in rows)/n,peak_private=max(q['memory']for q in rows),
         timing=calls,writing=writes,issues=issues,lines=sum(q['transactions']['n']for q in rows),
         bytes=sum(q['transactions']['bytes']for q in rows),ends=Counter(q['terminal']for q in rows))
def rotations(rows):
    must([r['role']for r in rows]==sum(sequence(),[]),'ordered conditions')
    blocks=[{q['role']:q for q in rows[i:i+4]}for i in range(0,len(rows),4)]
    values={}
    for name in ('rate','combat','inclusive','cpu','memory','p99','progress','max_core'):
        scores=defaultdict(list);zeros=[]
        for i,block in enumerate(blocks):
            a,b,c,d=[block[k][name]for k in ('original','text','file','both')]
            if min(a,b,c,d)<=0:zeros.append(i);continue
            scores['both_vs_old'].append(d/a)
            scores['text'].append(math.sqrt((b/a)*(d/c)))
            scores['file'].append(math.sqrt((c/a)*(d/b)))
            scores['interaction'].append((d/c)/(b/a))
        values[name]=dict(zero_blocks=zeros,ratios={k:interval(q)for k,q in scores.items()}if not zeros else None)
    return values
def review(tag,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p)
    must(all(sha(here/n)==v for n,v in s['audit'].items()),'registered')
    rows=[];roles=defaultdict(list);binary=next(iter(s['versions'].values()))
    for cmd in s['jobs']:
        name=cmd[0];mode=s['roles'][name]
        r=check(e/'实验'/slug(name),mode,binary);rows.append(r);roles[mode].append(r)
        print(name,r['frames'],r['terminal'],r['transactions']['n'],round(r['max_core'],2),r['issues'],flush=True)
    summary={k:quantities(v)for k,v in roles.items()}
    valid=(s['phase']=='check'and len(rows)==2 and all(q['transactions']['n']and q['journal']==q['copy']and not any(q['issues'].values())for q in rows)and
          summary['check']['writing']['candidateTicks']<summary['check']['writing']['nativeTicks'])
    paired=rotations(rows)if s['phase']=='factorial'else None
    save(e/'核验'/(slug(out)+'.json'),dict(method=sha(p),analysis=sha(Path(__file__)),binary=binary,phase=s['phase'],eligible_for_measurement=valid,
       observations=rows,by_arm=summary,contrast=paired,scope='Observed controls and decisions only. Repeated rotations at one castle start, not an independent panel. Fixed log order in paired audit. No game outcome comparisons.'))
    print('JOURNAL CHECK',valid,{k:(v['lines'],round(v['rate'],1),dict(v['writing']),v['issues'])for k,v in summary.items()})
if __name__=='__main__':review(*sys.argv[1:3])
