"""Quantify autonomous progress through two scripted *starting conditions*.

No actions are supplied. Only the external clock and load pacing change.
This panel is descriptive, not a study of win rates.
"""
from engine_run import *
from transition_review import readcase
from collections import defaultdict

def design(key,build,until):
    base=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    slug(key);slug(build)
    variants=dict(paced=dict(LAB_CLOCK='wall',LAB_PACE='60'),legacy=dict(LAB_CLOCK='wall'),
              simulated=dict(LAB_CLOCK='simulation',LAB_WAIT_FOR='observe'),
              waits=dict(LAB_CLOCK='simulation',LAB_WAIT_FOR='load'))
    jobs=[];ids={}
    for case,n,order in [('mirror',5760,['paced','legacy','waits','simulated']),('castle',3840,['legacy','simulated','paced','waits'])]:
        for idx,name in enumerate(order+list(reversed(order))):
            label=slug(f'{key}_{case}{idx}')
            extra=dict(LAB_RANDOM='1',LAB_CALLBACKS='1',**variants[name])
            jobs.append([label,'--mode','auto','--case',case,'--frames',str(n),'--threads','1',
               '--build',build,'--batch','480','--extra',json.dumps(extra,separators=(',',':'))])
            ids[label]=dict(domain=name,case=case)
    must(time.time()<until<=time.time()+86400,'finite study')
    save(base/'work'/(key+'.json'),dict(jobs=jobs,conditions=ids,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
          capacity=sha(here/'capacity.py'),versions={build:sha(d/'builds'/build/'bin/SkulGym.dll')},
          design=sha(base/'基准/design02.json'),issued=stamp(),until=until,planner=sha(Path(__file__)),
          purpose='Live decisions from synthetic castle entries. Two repeats per condition. No external tape, no scoring. Report entry and actual progress even if not reached.'))
    print('FROZEN autonomous clocks',key,len(jobs))

def review(key,name):
    root=envroot('SKUL_EVIDENCE');spec=read(root/'work'/(slug(key)+'.json'));items=[];grouped=defaultdict(list)
    for job in spec['jobs']:
        ref=job[0];d=root/'实验'/ref
        protection=read(d/'safety.json')
        must(not protection['faults'] and protection['no_clients'] and protection['original_binaries_unchanged'] and protection['save_unchanged'],'closure')
        q=readcase(d,job);must(q['script']is None and q['mode']=='auto' and not q['check']['proposed_diff'],'closed loop')
        cfg=spec['conditions'][ref]
        q.update(treatment=cfg['domain'],ended_early=q['ticks']<int(job[job.index('--frames')+1]))
        v=read(d/'slot01/e000/latest.json')
        q['visible']={k:v.get(k)for k in ('map','chapter','room','gold','bones','damage','taken','kills','hp','items','skull','nextSkull','playSeconds','why')}
        grouped[q['case']+'/'+q['treatment']].append(q)
        items.append(q)
    summaries={}
    for k,v in sorted(grouped.items()):
        must(len(v)==2,'duplicates')
        rows=dict(count=len(v),distinct_opening_rng=len({tuple(x['before_rng'])for x in v}),
              entry_observations=[x['entry']for x in v],rooms=[x['end']['room']for x in v],skulls=[x['end']['skull']for x in v],
              nominal_frames=sum(x['ticks']for x in v),total_wall=sum(x['wall']for x in v))
        reached=[x for x in v if x['entry']is not None]
        rows.update(entered=len(reached),real_entry=[x['control_until_entry_s']for x in reached],
              game_entry=[x['scaled_until_entry_s']for x in reached],pause_inputs=[x['pause_until_entry']for x in reached])
        rate=rows['nominal_frames']/rows['total_wall']
        summaries[k]=dict(**rows,rate=rate)
        print(k,rows['entry_observations'],[round(x,2)for x in rows['game_entry']],rows['pause_inputs'],rows['rooms'],round(rate,1))
    out=root/'核验'/slug(name);out.mkdir()
    save(out/'closed.json',dict(samples=items,summary=summaries,source=sha(root/'work'/(key+'.json')),code=sha(Path(__file__))))
    print('PASS live conditions',len(items))
if __name__=='__main__':review(*sys.argv[1:3])
