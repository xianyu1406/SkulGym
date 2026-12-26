"""Panel of fixed inputs on different original game conditions.
The complete allocation exists before the first new process. No adaptive agents.
"""
from engine_bench import *
from null_draw_review import inspect as draws
from collections import Counter
from capacity import survey
import numpy as np

def population(e):
    panel=e/'基准/heldperf.panel.json';order=e/'work/split_rate25.json'
    setup=read(panel);old=read(order)
    must(setup['kind']=='engineering-prefix'and setup['basis']==sha(e/'基准/design02.json')and
         setup['controller']==read(e/'基准/controller.json')['identity']and old['extra_design']==sha(panel),'registered engineering inputs')
    blocks=old['experiment_blocks'];checks=[]
    must(len(blocks)==24 and len(set(a['case']for a in blocks))==24,'distinct')
    for i,block in enumerate(blocks):
        case=block['case'];mode=setup['cases'][case];tokens=e/'实验'/block['reference']/'slot01/actions.bin'
        baseline=old['jobs'][4*i]
        must(mode==read(tokens.parent.parent/'manifest.json')['case']and
             baseline[baseline.index('--case')+1]==case and baseline[baseline.index('--frames')+1]==str(block['frames'])and
             sha(tokens)==old['input_sha'][baseline[0]] and tokens.stat().st_size==4*block['frames'],'donor binding')
        checks.append(dict(index=i,case=case,frames=block['frames'],reference=block['reference'],sha=sha(tokens),
           difficulty=mode['request']['difficulty'],type=mode['type'],tier=mode['request']['chapter'],
           assignment=0 if block['sequence'][0]=='typed'else 1))
    must(Counter(v['difficulty']for v in checks)=={k:2 for k in range(-1,11)},'difficulty coverage')
    return panel,order,checks
def row(tag,b,j,build,profile):
    options0=knobs(build,{'LAB_PRESENT_PATH':profile,'LAB_LOOP':'1'})
    return [slug('%s_%02d_%d'%(tag,b['index'],j)),'--case',b['case'],'--mode','engine','--build',build,'--frames',str(b['frames']),
       '--batch','960','--threads','1','--extra',json.dumps(options0,separators=(',',':')),'--panel','heldperf',
       '--tape','@runs/'+b['reference']+'/slot01/actions.bin']
def checked_sources():
    return {q:sha(here/q)for q in ('same_input_panel.py','engine_bench.py','engine_only_review.py','null_draw_review.py',
        'service_review.py','fidelity.py','evidence.py','time_review.py','contact_review.py','loop_budget.py','engine_run.py',
        'early_warning.py','capacity.py','resources.py','envelope.py','suite.py')}
def plan(name,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    panel,original,blocks=population(e);build='drawless26';q=d/'builds'/build
    actors=read(q/'engine-only.json');program=sha(q/'bin/SkulGym.dll')
    must(actors['program']==program and actors['extension']['metadata']==sha(e/'核验/geometry_calls26.json')and
         actors['extension']['source']==sha(here/'support/GeometryTrial.cs.in')and time.time()<until<=time.time()+86400,'candidate')
    previous={k:sha(e/'核验'/(k+'.json'))for k in ('geometry_bands26_bands','draw_audit26_support','draw_pair26_report')}
    must(all(p['qualified']for p in read(e/'核验/geometry_bands26_bands.json')['pairs'])and
         read(e/'核验/draw_pair26_report.json')['approved_for_comparison'],'pilot')
    jobs=[];signals={}
    for b in blocks:
        order=['original','geometry']
        if b['assignment']:order.reverse()
        for j,kind in enumerate(order+order[::-1]):
            item=row(name,b,j,build,kind);jobs.append(item);signals[item[0]]=kind
    must(not any((e/'实验'/q[0]).exists()for q in jobs),'spent')
    cfg=dict(issued=stamp(),until=until,audit=checked_sources(),version=sha(q/'engine-only.json'),previous=previous,
       versions={build:program},driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),
       design=sha(e/'基准/design02.json'),panel='heldperf',extra_design=sha(panel),base=sha(original),blocks=blocks,roles=signals,jobs=jobs,
       purpose='24 historical engineering starts, one normal fight and one boss per difficulty. No training, no scored deployment cases, no player inference. Charge every attempted process. Report strict complete state matching separately from common prefix and all conditional durations. Do not accept whole-trajectory speed in changed scenes.',
       primary='Wholly completed and mutually matching action tape, player, combat, economy, physics, room, game time and Unity random projections in all four clients. Equal weight across qualifying starts only. Separately quantify strict mismatches, event flags, early ends, and the ratio across these fixed-length portions before first core divergence.',
       secondary='Six pairwise projected distances include missing suffix as disagreement. Compare cross-arm to both within-arm repeats and within-base. Report paired geometric throughput over exact prefixes of at least 120 consecutive equal updates. Distinguish all missing cases and show repeatable baseline only. Bootstrap at start level with 20000 draws and a fixed analysis seed. Unknown equivalence remains unknown.')
    save(e/'work'/(slug(name)+'.json'),cfg)
    print('REGISTERED',len(jobs),'planned',sum(b['frames']*4 for b in blocks),'order',Counter(b['assignment']for b in blocks))
def validate_options0(e,p,s,i):
    q=s['jobs'][i];label=q[0];b=s['blocks'][i//4];actor=list(s['versions'])[0]
    must(q==row(p.stem,b,i%4,actor,s['roles'][label])and s['audit']==checked_sources()and
          s['extra_design']==sha(e/'基准/heldperf.panel.json')and s['base']==sha(e/'work/split_rate25.json')and
          sha(e/'实验'/b['reference']/'slot01/actions.bin')==b['sha'],'pinned input')
    d=envroot('SKUL_LAB');w=envroot('SKUL_REGISTER')
    must(sha(d/'builds'/actor/'bin/SkulGym.dll')==s['versions'][actor]and sha(d/'builds'/actor/'engine-only.json')==s['version']and
        sha(e/'基准/design02.json')==s['design']and all(sha(e/'核验'/(k+'.json'))==h for k,h in s['previous'].items()),'environment')
    must(time.time()<s['until']and not(e/'实验'/label).exists()and not any((z/'STOP').exists()for z in (d,w,e))and
        sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop']and
        not any((z.info['name']or'').lower()=='skul.exe'for z in psutil.process_iter(['name'])),'isolated')
def check_job(p,s,i):
    e=p.parent.parent;entry=s['jobs'][i];k=entry[0];h=e/'实验'/k;b=s['blocks'][i//4]
    rec=p.parent/(p.stem+'-receipts')/(k+'.json')
    x=read(rec);m=read(h/'manifest.json');o=m['options'];a=list(s['versions'])[0]
    must(x['study']==sha(p)and x['code']==0 and all(sha(h/key)==v for key,v in x['hashes'].items())and len(x['hashes'])==4,'receipt')
    must(m['case']==read(e/'基准/heldperf.panel.json')['cases'][b['case']]and o['case']==b['case']and
        o['frames']==b['frames']and o['batch']==960 and o['slots']==1 and o['threads']==1 and o['mode']=='engine'and
        o['tape']['sha']==b['sha']and o['extra']==json.loads(entry[entry.index('--extra')+1]),'execution')
    donor=e/'实验'/b['reference']/'slot01/actions.bin';must(sha(donor)==b['sha'],'input')
    metrics,traces=inspect_one(h,donor,s['versions'][a],1,b['frames'])
    must(not metrics['alarms']and not metrics['page_growth']and len(traces)==1,'protection')
    witness=draws(h/'slot01',s['roles'][k])
    return dict(metrics=metrics,evidence=witness,total=x['elapsed'],receipt=sha(rec)),traces[0]
def execute(name):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');p=e/'work'/(slug(name)+'.json')
    s=read(p);book=p.parent/(name+'-receipts');book.mkdir()
    g=Guard()
    for i,row0 in enumerate(s['jobs']):
        k=row0[0];validate_options0(e,p,s,i);v=survey(d,e,8,.35,g)
        facts=[t['facts']for t in v['readings']]
        safe=all(not allowance(g,t,[],1,1408,needed_disk(7200,960,1,1),e.drive[0])['causes']for t in facts)
        safe=safe and len({z['page_total']for z in facts})==1 and max(t['available']for t in facts)-min(t['available']for t in facts)<=384
        save(book/(k+'.entry.json'),dict(study=sha(p),ok=safe,readings=facts))
        if not safe:print('HELD',i,k,flush=True);return
        validate_options0(e,p,s,i)
        print('START',i,k,stamp(),flush=True)
        args=[arg.replace('@runs/',str(e/'实验')+os.sep)for arg in row0]
        env={a:b for a,b in os.environ.items()if a not in ENV_KEYS}
        t=time.perf_counter()
        result=subprocess.run([sys.executable,'-B','-u',str(here/'engine_run.py'),*args],cwd=here,env=env,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        elapsed=time.perf_counter()-t
        h=e/'实验'/k
        (book/(k+'.out')).write_bytes(result.stdout+result.stderr)
        save(book/(k+'.json'),dict(study=sha(p),at=stamp(),elapsed=elapsed,code=result.returncode,hashes={k0:sha(h/k0)for k0 in ('manifest.json','preflight.json','timing.json','safety.json')if(h/k0).exists()}))
        if result.returncode:print('INCOMPLETE',i,k,(result.stdout+result.stderr)[-420:].decode(errors='replace'),flush=True);return
        v,_=check_job(p,s,i);save(book/(k+'.verified.json'),v)
        print('PASS',i,k,v['metrics']['inputs'],round(v['metrics']['rate'],2),v['evidence']['skipped'],flush=True)
    print('PASS COMPLETE',name,len(s['jobs']),stamp())
if __name__=='__main__':execute(sys.argv[1])
