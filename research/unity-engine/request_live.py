"""Observe the effect of pacing actual async demand on fresh autonomous work, not fixed input.
In this contrast both arms read the same completion sites. Only the conditional delay changes.
"""
from engine_run import *
from async_wait_plan import arm
from async_wait_review import describe
from service_review import service
from time_review import Trace
from decision_pass import prepare,strict_int
from live_budget import marks,CAP
from collections import Counter,defaultdict
from block_review import interval,seed_bootstrap
import gzip,statistics,numpy as np

def command(name,case,panel,variant,program):
    must(variant in ('map','required'),'demand contrast')
    cfg=arm(variant)
    return [slug(name),'--mode','auto','--build',program,'--case',slug(case),'--panel',panel,'--threads','1',
            '--frames',str(CAP),'--batch','960','--extra',json.dumps(cfg,separators=(',',':'))]

def plan(key,program,predecessor,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    source=e/'work'/(slug(predecessor)+'.json');old=read(source)
    must(not(e/'work'/(slug(predecessor)+'.log')).exists()and time.time()<until<=time.time()+86400,'before primary series')
    file=e/'基准'/(old['panel']+'.panel.json');panel=read(file)
    must(old['extra_design']==sha(file)and panel['frames']==CAP and len(panel['groups'])==6,'unchanged inputs')
    meta=d/'builds'/slug(program)/'calls.json'
    must(sha(d/'builds'/program/'bin/SkulGym.dll')==read(meta)['library'],'traced build')
    jobs=[];variants={}
    for j,g in enumerate(panel['groups']):
        active=['map','required']
        if j%2:active.reverse()
        for n,mode in enumerate(active+active[::-1]):
            name=slug(f'{key}_{j}_{n}')
            must(not(e/'实验'/name).exists(),'new trial')
            jobs.append(command(name,g['case'],old['panel'],mode,program))
            variants[name]=mode
    spec=dict(issued=stamp(),until=until,jobs=jobs,roles=variants,panel=old['panel'],extra_design=sha(file),
          driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),design=old['design'],
          versions={program:read(meta)['library']},calls=sha(meta),prior=sha(source),
          audit={n:sha(here/n)for n in ('async_wait_plan.py','async_wait_review.py','request_live.py','live_budget.py','decision_pass.py')},
          purpose='Supplement to fresh autonomous recognition. Six untouched starts, each ABBA or BAAB with one build. Compare ready combat observations per active wall second first, actual control Hz and time-to-milestones second. Keep no opportunities, early ends, extra waits, gear and input diagnostics. No training.')
    save(e/'work'/(slug(key)+'.json'),spec);print('FROZEN',len(jobs),program)
def audit_one(row,program,variant,condition,sites):
    e=envroot('SKUL_EVIDENCE');p=e/'实验'/row[0];h=p/'slot01';m=read(p/'manifest.json')
    must(m['case']==condition and m['options']['extra']==arm(variant)and m['options']['mode']=='auto','conditions')
    s,records=service(p);must(s['controlled_inputs']==s['callback_count']and s['programs']==[sites['library']],'instance')
    t=Trace(h);journal=prepare(h)
    obs=describe(t,variant,sites['sequence'])
    must(journal['frames']==t.num and not t.facts()['checks']['proposed_diff'],'autonomous')
    k=read(t.recording/'planmeta.json')['columns'].split()
    with gzip.open(t.recording/'ledger.bin.gz','rb')as z:
        data=np.frombuffer(z.read(),'<f4').reshape(-1,len(k))
        visits=marks(strict_int(data[:,k.index('live')]),strict_int(data[:,k.index('room')]),read(t.folder/'batches.json'))
    ok=not (obs['unconfirmed']or s['resources']['pressure']or s['sentinels']['query_faults']or
            any(journal['issues'].values())or any(journal['alignment'].values())or not journal['terminal_connected'])
    values=journal['live']
    return dict(name=p.name,case=s['case'],variant=variant,frames=t.num,terminal=t.end['terminal'],room=t.latest['room'],
        elapsed=s['wall_active'],lifecycle=s['wall_inclusive'],ready_combat=values['fighting']['n'],firsts=visits,exposure=values,
        rate=s['effective_active_hz'],inclusive=s['inclusive_hz'],real_progress=s['logic_speed'],combat_rate=journal['rate']['fighting'],
        cpu=s['active_cpu_10k'],private=s['resources']['peak_private']['1'],additional=obs['exclusive_added_wait'],first_skull=obs['skull_change'],
        history=obs['equipment'],recorded=obs['pending_signals'],eligible=ok,pressure=s['resources']['pressure'],input_issues=obs['raw_errors'],
        action_journal=journal['ledger'],controls=journal['control_path'],polls=obs['source'])
def summarize(data):
    rates={};arms={}
    for v in ['map','required']:
        sub=[r for q in data.values()for r in q if r['variant']==v]
        if not sub:continue
        elapsed=sum(q['elapsed']for q in sub)
        arms[v]=dict(frames=sum(q['frames']for q in sub),active=elapsed,ready_combat=sum(q['ready_combat']for q in sub),
                    combat_hz=sum(q['ready_combat']for q in sub)/elapsed,controls_hz=sum(q['frames']for q in sub)/elapsed,
                    terminal_counts=Counter(q['terminal']for q in sub),extra_s=sum(q['additional']for q in sub),
                    arrivals={k:sum(x['firsts'][k]is not None for x in sub)for k in sub[0]['firsts']})
    for k in ('rate','combat_rate','inclusive','real_progress','cpu','private'):
        values=[];zero=[];diff=[]
        for key,rows in data.items():
            x=[r[k]for r in rows if r['variant']=='map'];y=[r[k]for r in rows if r['variant']=='required']
            must(len(x)==len(y)==2,'repeat')
            if min(x+y)<=0:zero.append(key)
            else:values.append(statistics.geometric_mean(y)/statistics.geometric_mean(x))
            diff.append(statistics.mean(y)-statistics.mean(x))
        rates[k]=dict(ratio=interval(values)if values and not zero else None,abs_delta=seed_bootstrap(diff)if diff else None,zero=zero)
    return dict(by_arm=arms,paired=rates)
def review(key,tag):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');path=e/'work'/(slug(key)+'.json')
    spec=read(path);panel=e/'基准'/(spec['panel']+'.panel.json')
    must(sha(panel)==spec['extra_design']and all(sha(here/k)==v for k,v in spec['audit'].items()),'protocol')
    starts=read(panel)['cases'];build=next(iter(spec['versions']));file=d/'builds'/build/'calls.json';meta=read(file)
    must(sha(file)==spec['calls']and meta['library']==spec['versions'][build],'observer')
    rows=defaultdict(list)
    for cmd in spec['jobs']:
        name=cmd[0];mode=spec['roles'][name];c=cmd[cmd.index('--case')+1]
        must(cmd==command(name,c,spec['panel'],mode,build),'run arguments')
        g=audit_one(cmd,build,mode,starts[c],meta);rows[c].append(g)
        print(name,mode,g['frames'],g['room'],round(g['combat_rate'],1),round(g['additional'],2),g['eligible'])
    held={k:v for k,v in rows.items()if all(x['eligible']for x in v)}
    must(set(rows)==set(starts),'every assigned condition')
    result=summarize(rows)
    save(e/'核验'/(slug(tag)+'.json'),dict(cases=rows,all_blocks=result,unflagged=summarize(held),retained=list(held),
         program=sha(Path(__file__)),reference=sha(path),scope='Same six fresh starts as main comparison. Measurement of action pacing only. Not additional independent samples or a win-rate experiment.'))
    print('AUDITED',len(held),'of',len(rows),result['by_arm'])
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(*sys.argv[2:5],float(sys.argv[5]))
    else:review(*sys.argv[1:3])
