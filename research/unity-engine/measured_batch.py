"""One guarded trial using a calibrated fixed workload and a measured efficiency profile.
Selection never spans cases. No actor, model, warm resets or follow-up tasks.
"""
from engine_sets import *
from capacity import survey
from native_capacity_export import reconstruct
from capacity_choice import choose

def pinned():
    return {q:sha(here/q)for q in ('measured_batch.py','capacity_choice.py','native_capacity_export.py',
        'cohort_contract.py','engine_sets.py','higher_group.py')}

def stable(c):
    return condition(c,build='pureclock26',workers=1,cores='os',memory='current',depth=1)

def certify(name,case,data,parents):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    f=e/'核验'/(slug(data)+'.json');z=read(f)
    must(case in ('tree','hero')and z['schema']=='native-capacity/1'and z['stats']==reconstruct(z['batches']),'measurement')
    example=stable(case);b=envelope(parents,example)
    must(sha(d/'builds/pureclock26/bin/SkulGym.dll')==b['program']and all(1<=v['width']<=8 and
       v['trial']in {x['certificate']for x in b['samples']}and
       v['load']['scene']==case and v['load']['program']==b['program']and v['load']['game']==b['engine']and
       v['load']['workers']==v['load']['cold_depth']==1 and v['load']['fixed']==v['load']['inputs']==example['frames']
       for v in z['batches']),'reference set')
    eligible=[stats for stats in z['stats'].values()if stats['batches']>=2]
    must(sorted(s['width']for s in eligible)==list(range(1,9)),'unsupported width')
    profile=dict(case=case,source=data,sha=sha(f),config=example,budget=b,engine=methods(),scripts=pinned(),
       controller=sha(e/'基准/controller.json'),design=sha(e/'基准/design02.json'),
       outside_volatility=2752,recorded=stamp(),
       evidence=sha(e/'核验/guard_stop26.json'),policy='Same workload only. Prefer lower CPU within 3 percent of best observed rate. Keep a pre-start margin above the continuous guard to absorb a previously measured external commit burst.')
    save(e/'核验'/(slug(name)+'.json'),profile)
    print('QUALIFIED',case,example['frames'],len(b['samples']),b['guard']['instance'])

def settings(name):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');key=e/'核验'/(slug(name)+'.json')
    cfg=read(key);f=e/'核验'/(slug(cfg['source'])+'.json');ref=read(f);b=cfg['budget'];case=cfg['case']
    must(cfg['sha']==sha(f) and cfg['engine']==methods()and cfg['scripts']==pinned() and cfg['config']==stable(case) and
          cfg['controller']==sha(e/'基准/controller.json')and cfg['design']==sha(e/'基准/design02.json') and cfg['outside_volatility']>=2752 and
          cfg['evidence']==sha(e/'核验/guard_stop26.json'),'version')
    must(ref['stats']==reconstruct(ref['batches'])and all(sha(e/'核验'/(slug(k)+'.json'))==h for k,h in b['files'].items())and
          b['engine']==sha(d/'content/UnityPlayer.dll')and b['program']==sha(d/'builds/pureclock26/bin/SkulGym.dll')and
          b['signature']==signature(cfg['config'])and
          b['guard']==dataclasses.asdict(solution(max(x['peak']for x in b['samples']))),'observed limit')
    rows=[dict(z,depth=1,qualified=True,problems=[])for z in ref['stats'].values()if z['batches']>=2]
    must(sorted(v['width']for v in rows)==list(range(1,9)),'measured range')
    return cfg,rows

def candidates(rows,g,observations,extra,needed,volume):
    must(len(observations)>=8 and extra>=512 and needed>0,'intake')
    for row in rows:
        w=row['width']
        votes=[allowance(g,x,[],w,extra,needed,volume)for x in observations]
        reasons={a for z in votes for a in z['causes']}
        free=[q['available']for q in observations]
        if len({q['page_total']for q in observations})!=1:reasons.add('paging change')
        if max(free)-min(free)>384:reasons.add('commit variation')
        if max(q['cpu']for q in observations)>55:reasons.add('existing CPU demand')
        row.update(problems=sorted(reasons),commit_slack=min(v['commit_margin']for v in votes),
                    ram_slack=min(v['ram_margin']for v in votes))
    return rows

def run(name,action,goal,cap):
    cfg,rows=settings(name);d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    c=cfg['config'];n=c['frames'];budget=cfg['budget'];g=Guard(**budget['guard'])
    must(type(cap)is int and 1<=cap<=8 and goal in ('single','throughput','cold')and action in ('info','check','run'),'arguments')
    values=[]
    print('场景',c['case'],'每进程输入',n,'固定 Unity 作业线程',c['threads'],'初始加载上限',c['depth'],flush=True)
    if action!='info':
        w=envroot('SKUL_REGISTER')
        must(not any((root/'STOP').exists()for root in (d,e,w)) and
             sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'] and
             not any((v.info['name']or'').lower()=='skul.exe'for v in psutil.process_iter(['name'])),'已有游戏或处于暂停状态')
        values=[q['facts']for q in survey(d,e,10,.35,g)['readings']]
        candidates(rows,g,values,cfg['outside_volatility'],needed_disk(n,960,1,1),e.drive[0])
        print('最低可用 MiB',dict(物理=min(x['free']for x in values),可提交=min(x['available']for x in values),
           系统盘=min(x['system_disk']for x in values),显存=min(x['gpu_free']for x in values)),flush=True)
    plan=choose(rows,goal,cap)
    if not plan:
        print('无可准入配置，未启动进程。');return 12
    selected=plan['choice'];width=selected['width']
    print('推荐进程数',width,'历史活跃帧/秒',round(selected['active_hz'],2),'历史含启停帧/秒',
          round(selected['cold_hz'],2),'每万帧 CPU 秒',round(selected['cpu10k'],2),flush=True)
    if action!='run':print('未启动客户端。');return 0
    label='fixed_'+c['case']+'_'+uuid.uuid4().hex[:14]
    print('本次批号',label,flush=True)
    p=e/'核验'/(name+'.json')
    save(e/'work'/(label+'.choice.json'),dict(at=stamp(),selection=plan,observations=values,profiles=rows,scope=sha(p)))
    register(label,[dict(c,slots=width)],time.time()+900,'One verified cold engine group, same case and controls, no policy.',[name],[budget])
    execute(label)
    v=e/'work'/(label+'-receipts')/f'{label}_00_w{width}.verified.json'
    if not v.exists():
        print('保护停止或执行未完成，保留记录并结束。');return 3
    x=review(label)
    if not x['approved_for_comparison']:
        print('未通过同进度核查，结果不计作提速。');return 4
    m=x['groups'][0]['metrics']
    print('本次通过',m['inputs'],'逻辑帧',m['steps'],'物理步',m['callbacks'],'次帧末回调')
    print('活跃帧/秒',round(m['hz'],2),'含启停帧/秒',round(m['cold'],2),'进程合计私有峰值 MiB',round(m['group_peak'],1))
    return 0

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('profile');p.add_argument('action',choices=('info','check','run'))
    p.add_argument('--goal',default='throughput',choices=('single','throughput','cold'))
    p.add_argument('--maximum',type=int,default=8,choices=range(1,9))
    q=p.parse_args()
    raise SystemExit(run(q.profile,q.action,q.goal,q.maximum))
