"""Independent operational comparison. Keep total exposure, active time and varying episode lengths separate."""
from engine_run import *
from confirmation_panel import create_job,choose,N
from evidence import result,Trace
from service_review import service
from session_health import lane
from decision_pass import prepare
from split_review import delivery
from verify_queries import typed,pooled
from common_work import sample,caps,measures,contrasts,complete_interval
from journal_review import lines
from predicate_review import pair_checks
from block_review import interval,seed_bootstrap
from collections import Counter,defaultdict
import numpy as np,csv,gzip

def price(t):
    opt=t.spec['options']['extra'];f=t.slot/'journal.tsv';g=t.slot/'budget.tsv';w=t.recording/'decisions.jsonl'
    with f.open(encoding='utf8')as h:records=[{k:int(x)for k,x in q.items()}for q in csv.DictReader(h,delimiter='\t')]
    journal=lines(w.read_bytes()if w.is_file()else b'',records,opt['LAB_ENTRYIO'],t.frequency)
    with g.open(encoding='utf8')as h:
        events=[{k:x if k in ('bits','event')else int(x)for k,x in q.items()}for q in csv.DictReader(h,delimiter='\t')]
    estimates=[q for q in events if q['event']=='estimate'];writes=[q for q in events if q['event']=='journal']
    must(len(events)==len(estimates)+len(writes)and [q['frame']for q in writes]==[q['frame']for q in records],'log order')
    lookup=pair_checks(estimates,opt['LAB_PREDICATE'])
    return dict(journal=journal,appraisal=lookup,hashes=[sha(f),sha(g)],record=sha(w)if w.exists()else None)
def read_run(e,spec,cmd,role,case):
    label=cmd[0];root=e/'实验'/slug(label);h=root/'slot01';t=Trace(h)
    plain=role=='stock';v=t.spec['options'];summary=result(root);res=summary['resource']
    program=spec['binaries'][v['build']];source=read(h/'admission.json')
    must(v['build']==('stock'if plain else spec['implementation'])and v['threads']==(0 if plain else 1)and
         t.spec['case']==case and v['mode']=='auto'and v['frames']==N and v['slots']==v['repeats']==1 and program==source['dll'],'assignment')
    opts=json.loads(cmd[cmd.index('--extra')+1])if '--extra'in cmd else{}
    must(v['extra']==opts,'flags')
    q=prepare(h,check_meter=not plain);n=t.num
    must(n==q['frames']and(n==N or t.end['terminal']!='budget'),'actual controls')
    log=lane(h,1,False);flags=Counter()
    flags.update(pressure=res['pressure'],no_progress=log['metrics']['stalled'],typing=log['metrics']['type_fault'],
       attributed=int(not log['attributed']),last=int(not q['terminal_connected']),unmatched=sum(q['issues'].values())+sum((q['alignment']or{}).values()))
    must((q['alignment']is None)==plain,'meter alignment availability')
    work=sample(root,dict(ledger=q['ledger'],n=n,eligibility=q['live'],milestones=dict(fight_1000=first_1000(h,t))),label,role)
    active=t.end['wall'];combat=q['live']['fighting']['n'];total=summary['wall']
    rates=dict(rate=n/active,inclusive=n/total,combat=combat/active,combat_inclusive=combat/total,cpu=t.end['process_cpu']*10000/n,
       private=res['peak_private']['1'],start=t.end['startup'],reset=t.end['reset'])
    details={'meter':'unavailable in stock binary'}
    if not plain:
        srv,_=service(root);actual=delivery(t);x=typed(h,0);y=pooled(h,0)
        must(srv['callback_count']==srv['controlled_inputs']==n and x and bool(y)==(opts['LAB_INDEX']=='guarded'),'observer')
        invoice=price(t)
        flags.update(edge=sum(num for ident,num in actual.items()if not ident.startswith('raw_')),proposal=t.facts()['checks']['proposed_diff'],
            appraisal=len(invoice['appraisal']['invalid']),typed=x['total']['faults'],pool=y['total']['faults']if y else 0)
        rates.update(p95=srv['pacing_us']['p95'],p99=srv['pacing_us']['p99'],max_core=float(np.max(t('core'))/1000),logic_speed=srv['logic_speed'])
        details=dict(controls=actual,invoice=invoice,phase=srv['pacing_us'],physics=srv['fixed_steps'],
           probes=srv['sentinels'],per_second=srv['logic_speed'],measurement=sha(h/'meter-000.f64'))
    return dict(label=label,role=role,n=n,eligible=combat,active=active,total=total,terminal=t.end['terminal'],last_room=t.latest['room'],
         chapter=t.latest['chapter'],events=log['types'],log=log['version'],code=program,rates=rates,extra=details,issues={k:v for k,v in flags.items()if v},batch=work)
def first_1000(h,t):
    from decision_pass import strict_int,expose
    from live_budget import bracket
    names=read(t.recording/'planmeta.json')['columns'].split()
    with gzip.open(t.recording/'ledger.bin.gz','rb')as f:z=np.frombuffer(f.read(),'<f4').reshape(-1,len(names))
    fight=expose(strict_int(z[:,names.index('live')]))['fighting']
    return bracket(np.flatnonzero(np.cumsum(fight)>=1000),read(t.folder/'batches.json'))
def quantities(rows):
    a=sum(v['active']for v in rows);s=sum(v['total']for v in rows);n=sum(v['n']for v in rows);c=sum(v['eligible']for v in rows)
    keys=set.intersection(*(set(v['rates'])for v in rows))
    m=Counter()
    for v in rows:m.update(v['events'])
    return dict(episodes=len(rows),inputs=n,usable=c,active=a,total=s,rate=n/a,combat=c/a,inclusive=n/s,combat_inclusive=c/s,
       median={k:statistics.median(v['rates'][k]for v in rows)for k in sorted(keys)},max_private=max(v['rates']['private']for v in rows),
       average_cpu=sum(v['rates']['cpu']*v['n']for v in rows)/n,terminal=Counter(v['terminal']for v in rows),
       thousand=sum(v['batch']['f1000']is not None for v in rows),room10=sum(v['last_room']>=10 for v in rows),logged=m,
       alerts=[v['label']for v in rows if v['issues']])
def compare(groups,a,b):
    if not groups:return None
    results={};points=defaultdict(list);differences=defaultdict(list);bound={}
    for name,rows in groups.items():
        left=[v for v in rows if v['role']==a];right=[v for v in rows if v['role']==b]
        must(len(left)==len(right)==2,'duplicate measurements')
        bound[name]=contrasts([q['batch']for q in left],[q['batch']for q in right])
        allowed=min(r['n']for r in rows)
        n=caps([allowed])if allowed>=960 else None
        def numbers(q):
            active=q['rates'].copy()
            if n:
                eq=measures(q['batch'],n)
                active.update(common_combat=eq['combat'],common_speed=eq['hz'])
            return active
        m=[numbers(z)for z in left];w=[numbers(z)for z in right]
        values={}
        for key in sorted(set.intersection(*(set(z)for z in m+w))):
            x=[z[key]for z in m];y=[z[key]for z in w]
            ratio=statistics.geometric_mean(x)/statistics.geometric_mean(y)if min(x+y)>0 else None
            delta=statistics.mean(x)-statistics.mean(y)
            points[key].append(ratio);differences[key].append(delta)
            values[key]=dict(ratio=ratio,delta=delta)
        results[name]=dict(common=n,estimates=values)
    stats={}
    for key,x in points.items():
        complete=all(v is not None for v in x)and len(x)==len(groups)
        stats[key]=dict(registered=interval(x)if complete else None,enumerated=complete_interval(x)if complete else None,
           missing=len(groups)-sum(v is not None for v in x),absolute=seed_bootstrap(differences[key]))
    return dict(per_case=results,metrics=stats,first_bounds=bound)
def audit(tag,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p)
    f=e/'基准'/(s['panel']+'.panel.json');v=read(f)
    must(sha(f)==s['extra_design']and all(sha(here/n)==z for n,z in s['audit'].items()),'source')
    initial=[e/'核验'/(name+'.json')for name in s['basis']]
    must(all(sha(path)==s['basis'][path.stem]for path in initial),'prior evidence')
    data=[read(x)for x in initial]
    must(s['choice']==choose(next(x for x in data if 'blocks'in x),next(x for x in data if 'by_arm'in x)),'selection')
    results={};valid={};arms=defaultdict(list);current=0
    for i,g in enumerate(v['groups']):
        order=g['order']if s['choice']['material']else[x for x in g['order']if x!='candidate']
        rows=[]
        for j,role in enumerate(order):
            key=slug(f'{tag}_{i}_{j}');cmd=s['jobs'][current];current+=1
            must(cmd==create_job(key,g['case'],s['panel'],s['implementation'],role,s['choice'])and s['roles'][key]==role,'treatment')
            row=read_run(e,s,cmd,role,v['cases'][g['case']]);rows.append(row);arms[role].append(row)
        results[g['case']]=rows
        if all(not x['issues']for x in rows):valid[g['case']]=rows
        print(g['case'],[(x['role'],x['n'],round(x['rates']['combat'],1),x['issues'])for x in rows])
    must(current==len(s['jobs'])and len(results)==6,'assignment coverage')
    def stats(items):
        return {a+'_'+b:compare(items,a,b)for a,b in [('reference','stock'),('candidate','stock'),('candidate','reference')]if a in arms}
    values={k:quantities(z)for k,z in arms.items()}
    save(e/'核验'/(slug(out)+'.json'),dict(registration=sha(p),cases=results,all_blocks=stats(results),unflagged=stats(valid),accepted=list(valid),
        by_arm=values,choice=s['choice'],observer=sha(Path(__file__)),scope='Six new castle starts. Separately measure cost and progress. No equal-exposure, exact-state, full-game, deployment or policy improvement claims.'))
    print('CLOSED',len(valid),{k:(z['inputs'],round(z['rate'],2),round(z['combat'],2),z['terminal'],z['alerts'])for k,z in values.items()})
if __name__=='__main__':audit(*sys.argv[1:3])
