"""Optional phase-three loader for one finite, fixed-input Unity group.
This module runs in the explicitly generated staging copy. Nothing is installed globally.
"""
from boot_profiles import profile
from engine_sets import *
from pure_local import candidates
from capacity_choice import choose
from capacity import survey
from native_capacity_export import reconstruct

def verify_code():
    q=read(here/'generation.json')
    must(q['changes']==['engine_bench.py','staggered_boot.py']and
       q['code']==sha(here/'boot_profiles.py')and all(sha(here/k)==v[1]for k,v in q['source'].items()),'private driver identity')
    return sha(here/'generation.json')
def validate(metrics):
    must(reconstruct(metrics['batches'])==metrics['stats'],'anonymous denominators')
    for x in metrics['batches']:
        y=x['load']
        must(y['fixed']==y['inputs']==6000 and y['scene']=='tree'and
           y['cold_depth']==3 and math.isclose(y['separation'],.65)and y['workers']==1,'window')
    must(set(metrics['stats'])=={str(v)for v in range(3,8)},'verified widths')
def enroll(key):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    file=e/'核验/native-width-express26.json';x=read(file);validate(x)
    checks=e/'核验/title_release26.json';summary=read(checks)
    must(summary['series']['express26']==sha(file)and
       all(v['cold_hz']>0 and v['including_wrapper']>0 and abs(v['active_hz'])<.1 for v in summary['paired'].values()),'independent paired validation')
    proof=envelope(['title_gap26','title_larger26','title_test26'],profile(3,'close'))
    must(all(t['load']['program']==proof['program']and t['load']['game']==proof['engine']and
         t['trial']in {q['certificate']for q in proof['samples']}for t in x['batches']),'cohort binding')
    inputs=['pure_local.py','batch_delivery.py','boot_profiles.py','native_capacity_export.py']
    meta=dict(created=stamp(),case='tree',programme=proof['program'],actuator=sha(e/'实验/tree01/slot01/actions.bin'),
          controller=sha(e/'基准/controller.json'),loop=proof['engine'],methods=methods(),choice=sha(here/'capacity_choice.py'),
          code=sha(here/'pure_local.py'),sources=[dict(key=file.stem,sha=sha(file),widths=list(range(3,8)),depth=3)],budgets={'3':proof},
          fixed={k:sha(here/k)for k in inputs},created_from=verify_code(),results=sha(checks))
    save(e/'核验'/(slug(key)+'.json'),meta)
    print('ELIGIBLE',key,len(proof['samples']),proof['guard'])
def run_local(key,op,limit):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');record=e/'核验'/(slug(key)+'.json');x=read(record)
    must(x['created_from']==verify_code()and x['results']==sha(e/'核验/title_release26.json')and
         all(sha(here/k)==v for k,v in x['fixed'].items()),'load source')
    w=envroot('SKUL_REGISTER')
    must(not any((a/'STOP').exists()for a in (e,w,d))and sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'reservation')
    must(not any((p.info['name']or'').lower()=='skul.exe'for p in psutil.process_iter(['name'])),'game active')
    readings=[t['facts']for t in survey(d,e,10,.35)['readings']]
    rows=candidates(x,readings);result=choose(rows,'cold',limit)
    if result is None:
        print('没有验证通过的三进程初始化组合，交由基本版另做预检。',flush=True)
        return 12
    chosen=result['choice'];width=chosen['width']
    print('按实际余量选取',width,'路，最多三个客户端同时初始化。历史含启停每秒',
       round(chosen['cold_hz'],1),'个逻辑帧。',flush=True)
    if op=='check':return 0
    must(op=='run','action')
    label='batch_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
    # From this point on, a partial launch must never request a fallback run.
    save(e/'work'/(label+'.choice.json'),dict(at=stamp(),source=sha(record),readings=readings,candidates=rows,selection=result))
    register(label,[profile(width,'close')],time.time()+900,'Single launch, measured title overlap, no inference.',previous=[key],envelopes=[x['budgets']['3']])
    print('独立批次',label,flush=True)
    execute(label)
    verification=e/'work'/(label+'-receipts')/(label+'_00_w'+str(width)+'.verified.json')
    if not verification.exists():
        print('本次没有完成。保留进程和准入记录，不自动重试。')
        return 3
    q=review(label);g=q['groups'][0]['metrics']
    if not q['approved_for_comparison']:
        print('状态不一致，本批不能作为同量加速证据。')
        return 4
    print('全部通过。逻辑帧',g['inputs'],'物理步',g['steps'],'帧末回调',g['callbacks'],
       '活跃总帧/秒',round(g['hz'],2),'含启停总帧/秒',round(g['cold'],2))
    return 0
if __name__=='__main__':
    if sys.argv[1]=='publish':enroll(sys.argv[2])
    else:raise SystemExit(run_local(sys.argv[1],sys.argv[2],int(sys.argv[3])))
