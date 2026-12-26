"""Observe two legal mirror-10 profiles on the selected candidate, without fitting or scoring a win rate.
Separate engineering start IDs and no replacements. Early game physics and inference remain intact.
"""
from engine_run import *
from journal_trial import options
from journal_review import check
from cadence_panel import seeds_from
from service_review import service
from time_review import Trace
import random

N=288000
def reserve(panel,tag,excluded,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');source=e/'work/late_control25.json'
    previous=read(source);selected=read(e/'work/confirmation25.json')
    must(selected['choice']['transactions']=='both'and not selected['choice']['index'],'path')
    base=e/'基准';start=base/(slug(panel)+'.panel.json');assign=e/'work'/(slug(tag)+'.json')
    must(not start.exists()and not assign.exists()and time.time()<until<=time.time()+86400,'new bounded panel')
    locked=read(base/'design02.json');controller=read(base/'controller.json')
    must(controller['identity']==locked['program']and sha(d/'stage9b/bin/SkulGym.dll')==controller['files']['bin/SkulGym.dll'],'baseline')
    seen=set(excluded)|set(seeds_from(locked))
    for p in base.glob('*.panel.json'):seen.update(seeds_from(read(p)))
    count=len(seen);cases={};arms=[]
    sys.path.insert(0,str(d/'stage9b'))
    from pilot.config import RunConfig
    from pilot.options import choose_tech
    rng=random.Random('Two cold hard-mode stress cases. One new panel in two builds.')
    for j,trait in enumerate(('full','none')):
        z=rng.randrange(1,2**30);must(z not in seen,'collision');seen.add(z)
        name=slug(f'{panel}_{j}')
        req=RunConfig(difficulty='dm10',traits=trait,chapter=1,start='castle',skip_story=False,fps=0,cleared_through=9).payload(z)
        req['techMask']=choose_tech('all',10,'auto',req['clearedThrough'])
        must(req['difficulty']==10 and not req['rookie']and req['history']and req['techMask']==locked['cases']['mirror']['request']['techMask'],'profile')
        cases[name]=dict(request=req,type='castle',practice=False,wallet=dict(darkQuartz=0,unlocked=[],previous=None))
        arms.append((name,trait))
    build0,build1=list(dict.fromkeys(previous['roles'].values()))
    order=[(0,build0),(1,build1),(1,build0),(0,build1)]
    jobs=[];roles={}
    for i,(j,name)in enumerate(order):
        k=slug(f'{tag}_{i}');case,trait=arms[j]
        jobs.append([k,'--panel',panel,'--case',case,'--threads','1','--build',name,'--mode','auto','--batch','960','--frames',str(N),
               '--extra',json.dumps(options('both'),separators=(',',':'))])
        roles[k]=trait
    scope='Two new origins for higher difficulty and engineering stress. Two builds, one cold start each at each origin. All available technology, full or zero witch traits on different seeds. No human inputs, reruns, forced progression, tuning or win-rate inference. Preserve failure state. Require result UI plus increased native progress for a confirmed mirror ending.'
    save(start,dict(issued=stamp(),cases=cases,order=order,excluded=count,basis=sha(base/'design02.json'),controller=controller['identity'],
        kind='engineering-prefix',source=sha(Path(__file__)),scope=scope))
    save(assign,dict(issued=stamp(),until=until,jobs=jobs,roles=roles,panel=panel,extra_design=sha(start),design=previous['design'],
         versions=previous['versions'],base=sha(source),driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),
         audit={k:sha(here/k)for k in ('mirror_check.py','journal_trial.py','journal_review.py','decision_pass.py','service_review.py','split_review.py')},
         purpose=scope))
    print('FROZEN',count,len(cases),len(jobs),sha(start))
def classify(begin,last):
    old=(begin.get('chapter')=='HardmodeCastle'and begin.get('clearedLevel')==9 and begin.get('rookie')is False
        and begin.get('difficulty')==last.get('difficulty')==10 and last.get('rookie')is False and begin.get('normalFlag')is True
        and not begin.get('resultSource')and not begin.get('outcome')and begin.get('frame')==0)
    ui=last.get('resultSource')in ('UI.GameResult.ShowEndingResult','UI.EndingGameResult.Show')
    award=last.get('clearedLevel',-1)>=10 and last.get('wins',-1)>begin.get('wins',0)
    status=last.get('outcome')=='victory'
    return dict(begin=old,interface=ui,native_credit=award,terminal_label=status,
       ending_observed=bool(old and ui and status and award and last.get('stop')is False and last.get('bossKills',0)>0))
def review(tag,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p);f=e/'基准'/(s['panel']+'.panel.json')
    must(sha(f)==s['extra_design']and all(sha(here/n)==v for n,v in s['audit'].items()),'scope')
    conditions=read(f)['cases'];results=[]
    for job in s['jobs']:
        k=job[0];r=e/'实验'/slug(k);v=conditions[job[job.index('--case')+1]];spec=read(r/'manifest.json')
        program=s['versions'][job[job.index('--build')+1]];role=s['roles'][k]
        must(spec['case']==v and spec['options']['frames']==N and spec['options']['threads']==1,'profile selection')
        checks=check(r,'both',program);root=r/'slot01';t=Trace(root)
        first=read(t.folder/'entry.json');last=t.latest;marks=classify(first,last)
        must(first['traits']==last['traits']==v['request']['traits']and (not any(first['traits']))==(role=='none')and marks['begin'],'traits')
        must(first['wins']==v['request']['wins'] and first['tech']==last['tech'] and
             len(set(first['tech']))==v['request']['techMask'].bit_count(),'technology coverage')
        x,_=service(r);alerts=any(checks['issues'].values())
        evidence=dict(role=role,source=sha(t.folder/'entry.json'),terminal=sha(t.folder/'latest.json'),read=checks,
             verification=marks,program=program,native_alert=bool(marks['terminal_label']!=marks['ending_observed']),
             evidence_ok=not alerts,callbacks=x['callback_count'],physics=x['fixed_steps'],
             state={label:{a:z[a]for a in ('frame','difficulty','traits','tech','clearedLevel','wins','outcome','resultSource','hp','taken',
                  'damage','healing','bossKills','room','chapter','map','skull','nextSkull','playSeconds','why')}for label,z in [('start',first),('end',last)]})
        results.append(evidence)
        print(k,role,t.num,t.end['terminal'],last['chapter'],last['room'],last['skull'],last['nextSkull'],marks,checks['issues'])
    save(e/'核验'/(slug(out)+'.json'),dict(registration=sha(p),observations=results,program=sha(Path(__file__)),
       scope='Two engineering seeds with different legal starting traits, repeated across equivalent builds. No difficulty or trait effect estimate and no success-rate evaluation.'))
if __name__=='__main__':review(*sys.argv[1:3])
