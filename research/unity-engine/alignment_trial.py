"""Test whether a bounded pre-play title interval is retained through loading."""
from __future__ import annotations
from clock_phase import sample
from time_tape import *
import csv,statistics
def prepare(key,build,sources,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    slug(key);slug(build)
    must(time.time()<until<=time.time()+86400 and 0<len(sources)<=6,'bounds')
    plan=[];checks={}
    for i,name in enumerate(sources):
        directory=e/'核验/pairedtime01'/slug(name)
        tape=directory/'input.bin';side=directory/'input.times'
        spec=read(e/'work/pairedtime01.json')['inputs'][name]
        must(sha(tape)==spec['tape'] and sha(side)==spec['clock'],'external data')
        conditions=['observe','hold','center','center','hold','observe']
        if i%2:conditions.reverse();conditions=conditions[2:]+conditions[:2]
        for j,setting in enumerate(conditions):
            tag=slug(f'{key}_{i}_{j}')
            extra=dict(LAB_CLOCK='simulation',LAB_REPLAY_DELAY='1',LAB_TRACE_RATE='free',LAB_RANDOM='1',
                 LAB_CALLBACKS='1',LAB_TITLE_PHASE=setting)
            row=[tag,'--mode','full','--build',build,'--threads','1','--case',spec['case'],'--tape',str(tape),
                 '--batch','480','--frames',str(spec['frames']),'--extra',json.dumps(extra,separators=(',',':'))]
            plan.append(row);checks[tag]=dict(reference=name,**spec)
    save(e/'work'/(key+'.json'),dict(jobs=plan,sources=checks,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
      capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),versions={build:sha(d/'builds'/build/'bin/SkulGym.dll')},
      issued=stamp(),until=until,source=sha(Path(__file__)),purpose='Measure first physics offset after title idle, uniform paced title, and one bounded private-title interval; same input and clock sidecars in gameplay. No edits to physics or entities.'))
    print('FROZEN title diagnostic',len(plan))
def review(key,tag):
    e=envroot('SKUL_EVIDENCE');s=read(e/'work'/(slug(key)+'.json'))
    result=[];contrasts=[];anchor={}
    for job in s['jobs']:
        name=job[0];d=e/'实验'/name;slot=d/'slot01'
        protocol=s['sources'][name];path=Path(job[job.index('--tape')+1])
        must(sha(path)==protocol['tape']and sha(path.with_suffix('.times'))==protocol['clock'],'timecode')
        safety=read(d/'safety.json')
        must(not safety['faults']and safety['no_clients']and safety['save_unchanged']and safety['original_binaries_unchanged'],'shutdown')
        info,steps,predicted=sample(path.with_suffix('.times'),d);t=Trace(slot)
        mode=t.spec['options']['extra']['LAB_TITLE_PHASE']
        with (slot/'initial-phase.tsv').open(encoding='utf-8-sig')as f:
            rows={r['stage']:r for r in csv.DictReader(f,delimiter='\t')}
        must(('capture'in rows)==(mode=='center')and all(k in rows for k in ['before','ready','world']),'title logging')
        def fraction(d):
            step=float(d['step']);return (float(d['time'])-float(d['physical']))%step/step
        title={k:fraction(r)for k,r in rows.items()}
        now=float(rows['world']['capture']);must(abs(now-1/60)<1e-6,'title interval not restored')
        must(all(int(rows['idle-'+str(i)]['frame'])==int(rows['before']['frame'])+i for i in range(1,7)),'idle frame skipped')
        key0=protocol['reference']+'/'+mode
        if key0 in anchor:
            other=anchor[key0]
            q=intrinsic(other,t)
            contrasts.append(dict(key=key0,metrics=q))
        else:anchor[key0]=t
        info.update(role=mode,ref=protocol['reference'],title=title,before_fixed=int(rows['before']['fixed']),
             world_fixed=int(rows['world']['fixed']),fixed_in_idle=int(rows['ready']['fixed'])-int(rows['before']['fixed']),
             title_capture=float(rows['capture']['capture'])if mode=='center'else None,
             applied_phase=title['world'],controls=t.num,terminal=t.end['terminal'],end=t.end['endpoint'])
        result.append(info)
        print(name,mode,'ready and world fraction',round(title['ready'],5),round(title['world'],5),'steps forecast errors',info['wrong'])
    save(e/'核验'/(slug(tag)+'.json'),dict(program=sha(Path(__file__)),measures=result,contrasts=contrasts))
    print('PASS pre-play records',len(result))
if __name__=='__main__':review(*sys.argv[1:3])
