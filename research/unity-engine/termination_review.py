"""Read-only, local lifecycle classification, without inferring event time from file position."""
from engine_run import *
from session_health import scan
from exception_context import classify
import csv
FIRST='Platforms.PlatformManager.<InitializeDataGetterAndSetter>b__33_0'
DISABLE='Characters.Gear.Quintessences.RunAction.OnDisable'
BEGIN='[Ledger] controlled inputs closed'
END='[Ledger] before quit call'

def entries(lines):
    before=[j+1 for j,s in enumerate(lines)if s.strip()==BEGIN];after=[j+1 for j,s in enumerate(lines)if s.strip()==END]
    markers=len(before)==len(after)==1 and before[0]<after[0]
    _,events=scan(lines);classified=classify(lines,events)
    found=[]
    for e in classified:
        k=e['observed_owner'];n=e['line']
        if k not in (FIRST,DISABLE):continue
        stage='without_boundaries'
        if markers:stage='before_close'if n<before[0]else'after_quit_marker'if n>after[0]else'between'
        found.append(dict(line=n,scene=e['scene'],later_scene=e['next_stage']is not None,stage=stage,
             role='platform'if k==FIRST else'ability',kind=e['kind'],remaining=len(lines)-n))
    adjacent=sum(v['role']=='platform'and w['role']=='ability'and w['line']-v['line']<=30 for v,w in zip(found,found[1:]))
    return dict(stages=dict(before=before,after=after),bounded=markers,native_events=len(classified),events=found,
         platform=sum(v['role']=='platform'for v in found),ability=sum(v['role']=='ability'for v in found),adjacent=adjacent)

def observe(h):
    root=h.parent;opts=read(root/'manifest.json')['options']
    log=h/'player.log';seq=sorted(h.glob('e[0-9][0-9][0-9]/latest.json'))
    safe=read(root/'safety.json')
    must(safe['no_clients']and safe['save_unchanged']and safe['original_binaries_unchanged'],'safety')
    v=read(seq[-1])if seq else{}
    summary=entries(log.read_text('utf8',errors='replace').splitlines())if log.is_file()else None
    return dict(name=root.name,slot=h.name,slots=opts['slots'],case=opts['case'],build=opts['build'],mode=opts['mode'],repeats=opts['repeats'],
        completed=len(seq),last=sha(seq[-1])if seq else None,terminal=read(seq[-1].with_name('result.json'))['terminal']if seq and seq[-1].with_name('result.json').is_file()else None,
        last_observation={k:v.get(k)for k in ('essence','frame','chapter','room','hasEssence','essenceCd')},
        digest=sha(log)if summary else None,report=summary,admission=sha(h/'admission.json'),safety=sha(root/'safety.json'))

def counts(items):
    c=Counter();endings=Counter();facets=Counter();paired=Counter()
    for r in items:
        c['clients']+=1;q=r['report']
        if not q:c['no_log']+=1;continue
        c['traced']+=1
        c['unknown_end']+=int(not r['last'])
        if r['last']:endings[r['last_observation']['essence'] or 'no_observed_ability']+=1
        if q['ability']:facets[r['last_observation']['essence']or'no_observed_ability']+=1
        c.update(ability=q['ability'],platform=q['platform'],adjacent=q['adjacent'],marked=int(q['bounded']),clients_affected=int(bool(q['ability'])),
                 later=sum(v['later_scene']for v in q['events']),events=len(q['events']))
        paired.update(i['stage']for i in q['events'])
    return dict(totals=c,at_end=endings,affected=facets,boundaries=paired)
def historical(snapshot,cohorts,out):
    e=envroot('SKUL_EVIDENCE');p=e/'成本'/slug(snapshot);target=e/'核验'/(slug(out)+'.json')
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    from streaming_delivery import Gate
    safe=Gate(e,envroot('SKUL_LAB'));safe.ensure()
    must(read(p/'summary.json')['table']==sha(p/'attempts.csv'),'cohort changed')
    with (p/'attempts.csv').open(encoding='utf-8-sig')as f:
        trials={item['tag']:item['safety']for item in csv.DictReader(f)if item['mode']=='auto'}
    extra={};sources={}
    for name in cohorts:
        plan=e/'work'/(slug(name)+'.json')
        q=read(plan);sources[name]=sha(plan)
        for j in q['jobs']:
            must(j[j.index('--mode')+1]=='auto'and j[0]not in trials,'unique autonomous case')
            extra[j[0]]=name
    records=[];missing=[]
    for label in [*trials,*extra]:
        safe.ensure();root=e/'实验'/slug(label)
        if not (root/'safety.json').exists():
            must(label in extra and not root.exists(),'missing safety record');missing.append(label);continue
        if label in trials:must(sha(root/'safety.json')==trials[label],'receipt changed')
        seats=sorted(root.glob('slot*/admission.json'))
        must(len(seats)==read(root/'safety.json')['admissions'],'clients')
        for f in seats:
            v=observe(f.parent);v['group']=extra.get(label,'historical');records.append(v)
    split=sorted({(u['group'],u['slots'],u['build']=='stock')for u in records})
    groups={str(g)+'_'+str(n)+('_old'if old else'_lab'):counts([x for x in records if (x['group'],x['slots'],x['build']=='stock')==(g,n,old)])for g,n,old in split}
    summary=counts(records)
    save(target,dict(source=sha(p/'attempts.csv'),additional=sources,records=records,by_group=groups,counts=summary,no_launch=missing,scope='Autonomous observations. Last equipped essence does not establish component state at exception. Without a shutdown marker, no claim about timing or impact. Raw console messages cannot establish any network delivery.',code=sha(Path(__file__)),budget=safe.status()))
    print('LIFECYCLE',dict(summary['totals']),dict(summary['affected']))
    for k,q in groups.items():print(k,q['totals']['clients'],q['totals']['clients_affected'],q['at_end']['Griffon'],q['totals']['adjacent'],q['totals']['later'])
if __name__=='__main__':historical(sys.argv[1],sys.argv[3:],sys.argv[2])
