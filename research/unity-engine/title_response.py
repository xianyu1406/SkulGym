"""Re-open the actual input traces. Distinguish receipt validity from the scientific result."""
from title_residual import *
from null_draw_review import inspect as geometry
from engine_only_review import projection
from collections import defaultdict
import csv

TOL=1e-4
def at_title(t,arm):
    f=t.slot/'initial-phase.tsv'
    if arm=='off':
        must(not f.exists(),'no title patch in original')
        return None
    with f.open('r',encoding='utf-8-sig')as h:table=list(csv.DictReader(h,delimiter='\t'))
    names=['before','clock','idle-1','idle-2','idle-3']+(['capture']if arm in TARGETS else [])+['idle-4','idle-5','idle-6','ready','world']
    must([r['stage']for r in table]==names,'title sequence')
    rows={q['stage']:{k:float(x)for k,x in q.items()if k!='stage'}for q in table}
    ready=rows['ready'];entry=rows['world'];period=entry['step']
    must(all(rows['idle-'+str(i)]['frame']==rows['before']['frame']+i for i in range(1,7)),'no missed frame')
    must(entry['frame']==t('unity')[0] and entry['fixed']==t('fixed')[0]and ready['frame']<=entry['frame'],'launch chronology')
    must(abs(entry['physical']-t('fixed64')[0])<1e-9 and abs(entry['time']-t('time64')[0])<1e-9,'title handoff')
    must(all(abs(q['step']-period)<1e-8 and q['scale']==1. for q in rows.values()),'no game scale or step edits')
    must(all(abs(q['capture']-period)<1e-7 for name,q in rows.items()if name not in ('before','capture','idle-4')),'normal intervals')
    applied=rows['idle-4']['delta']
    if arm in TARGETS:
        v=rows['capture']['capture']
        must(period-1e-7<=v<=2*period+1e-7 and abs(v-applied)<1e-7,'single prescribed interval')
    else:must(abs(applied-period)<1.e-7,'hold')
    phase=lambda item:(item['time']-item['physical'])/item['step']
    return dict(file=sha(f),phase_before=phase(rows['before']),phase_ready=phase(ready),phase_entry=phase(entry),
                wait=entry['frame']-ready['frame'],capture=applied,period=period,
                fixed_in_six=ready['fixed']-rows['before']['fixed'])

def pair(a,b):
    n=min(a.num,b.num)-1
    times=next((j for j in range(n)if a('delta')[j+1]!=b('delta')[j+1]or a('fixedDt')[j+1]!=b('fixedDt')[j+1]),n)
    d=np.flatnonzero((a('fixedNext')-a('fixed'))[:n]!=(b('fixedNext')-b('fixed'))[:n])
    w=projection(a,b)
    return dict(common=n,common_schedule=times,physics_changes=len(d),
        first_step_difference=int(d[0])if len(d)else None,step_differences_matched_schedule=int(np.count_nonzero(d<times)),
        projection=w)

def score(rows,comparisons,pilot):
    matched=[r for r in rows if r['target']is not None]
    valid=all(v['error']is not None and v['error']<=TOL for v in matched)
    forecast=all(q['miss64']==q['miss32']==0 for q in rows)
    findings=defaultdict(Counter)
    for t in comparisons:
        a,b=t['arms']
        label=a if a==b else 'across'
        z=findings[label]
        z['pairs']+=1
        z['complete_same_schedule']+=int(t['common']==t['common_schedule'])
        z['physics_diff']+=int(t['physics_changes']>0)
        z['physics_diff_same_clock_prefix']+=int(t['step_differences_matched_schedule']>0)
        z['core_matches']+=int(t['projection']['equivalent'])
        z['repeat_diff']+=int(t['projection']['other'].get('inputRepeat',0)>0)
    trigger=[v for v in matched if v['case']==20]
    wanted=dict(early=2,center=3,late=4)
    tasks=all(v['trigger']==wanted[v['arm']]and v['on_schedule']for v in trigger)
    counts=Counter(v['arm']for v in trigger)
    ok=bool(pilot and valid and forecast and len(rows)==10 and counts==Counter({t:2 for t in TARGETS})and tasks)
    return dict(controlled=bool(matched and valid),accurate=forecast,ready_for_extension=ok,
       diagnostics=dict(trajectories=len(rows),total=sum(r['n']for r in rows),covered=sum(r['n']-1 for r in rows),
         target_count=len(matched),on_target=sum(r['error']is not None and r['error']<=TOL for r in matched),
         timings=[(v['arm'],v['trigger'])for v in trigger],pairs=dict(findings)))

def review(tag,result):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    plan=e/'work'/(slug(tag)+'.json');s=read(plan);receipts=plan.parent/(tag+'-receipts')
    panel,_,cases=population(e);build=next(iter(s['versions']));sig=s['versions'][build]
    must(len(s['versions'])==1 and s['targets']==TARGETS and s['code']==binding() and s['sources']==checked_sources()and
         s['extra_design']==sha(panel)and s['design']==sha(e/'基准/design02.json')and
         read(receipts/'protocol.json')['protocol']==sha(plan) and sha(d/'builds'/build/'bin/SkulGym.dll')==sig,'binding')
    blocks=s['blocks']
    if s.get('packing'):
        from title_packing import verify
        blocks=verify(s,e)
    rows=[];pairs=[];idx=0
    for c in blocks:
        must(c==dict(cases[c['index']],order=c['order']),'case')
        traces=[]
        for arm in c['order']:
            job=s['jobs'][idx];idx+=1
            name=job[0];folder=e/'实验'/name;file=receipts/(name+'.json')
            v=read(file);opts=read(folder/'manifest.json')['options']
            must(v['exit']==0 and len(v['hashes'])==4 and all(sha(folder/k)==h for k,h in v['hashes'].items()),'sealed exit')
            must(arm==s['roles'][name]and opts['extra']==json.loads(job[job.index('--extra')+1])and
               opts['extra']['LAB_PRESENT_PATH']=='original' and opts['extra']['LAB_TITLE_PHASE']==arm,'intervention')
            original=e/'实验'/c['reference']/'slot01/actions.bin'
            must(sha(original)==c['sha'] and read(folder/'manifest.json')['case']==read(original.parent.parent/'manifest.json')['case'],'case identity')
            z,records=inspect_one(folder,original,sig,1,c['frames']);t=records[0]
            must(len(records)==1 and not z['alarms']and not z['page_growth']and t.num>1 and t.num==z['callbacks'],'coverage')
            must(np.all(np.abs(t('capture32')-1./60)<1.e-7) and np.all(np.diff(t('unity'))==1),'gameplay clock')
            ti=at_title(t,arm);g=geometry(t.slot,'original');must(not g['skipped'],'geometry')
            u=temporal(t);target=TARGETS.get(arm);phase=u['phase']
            err=abs(phase-target) if phase is not None and target is not None else None
            j=6046
            trigger=int(t('fixedNext')[j]-t('fixed')[j])if t.num>j+1 else None
            on_schedule=bool(t.num>j+1 and u['changes'][:1]==[j]and np.all(t('delta')[1:j+1]==t('fixedDt')[1:j+1])and
                abs(t('fixedDt')[j+1]/t('fixedDt')[j]-.2)<1e-6 and t('delta')[j+1]==t('fixedDt')[j+1])
            rows.append(dict(case=c['index'],arm=arm,label=name,n=t.num,phase=phase,target=target,error=err,
                  title=ti,trigger=trigger,on_schedule=on_schedule,miss64=u.get('native64',{}).get('mismatch'),
                  miss32=u.get('scaled32',{}).get('mismatch'),switches=u['changes'],meter=u['evidence'],receipt=sha(file),
                  geometry=g,metrics=z))
            traces.append(t)
            print(name,arm,'origin',round(phase,6)if phase is not None else None,'steps',trigger,'observed',u['changes'][:2],flush=True)
        for a,b in combinations(range(len(traces)),2):
            pairs.append(dict(pair=[a,b],case=c['index'],arms=[c['order'][a],c['order'][b]],**pair(traces[a],traces[b])))
    must(idx==len(s['jobs'])==len(rows),'all assignments')
    data=score(rows,pairs,s['pilot'])
    save(e/'核验'/(slug(result)+'.json'),dict(**data,pilot=s['pilot'],rows=rows,comparisons=pairs,source=sha(plan),
              program=sig,analysis=sha(Path(__file__)),evidence=sha(here/'null_draw_review.py'),tolerance=TOL,
              scope='Same pre-recorded masks; a controlled initial clock on the title is not full state identity. Excludes the last unbracketed interval only for step prediction. Includes all actual callbacks.'))
    print('OBSERVED',data)
if __name__=='__main__':review(*sys.argv[1:3])
