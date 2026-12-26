"""A single, resource-gated original game batch. Only calibrated profiles can be run.
This launcher is separate from the earlier OS placement and from any player policy.
"""
from engine_sets import *
from measured_batch import candidates
from cache_results import product
from native_capacity_export import reconstruct
from capacity_choice import choose
from capacity import survey

SCOPE=('engine_l3_26','group_flight26','group_range26','cache_six26','cache6_confirm26','cache7_confirm26','cache8_confirm26')
def version():
    return {q:sha(here/q)for q in ('topology_launch.py','measured_batch.py','capacity_choice.py','native_capacity_export.py',
       'cohort_contract.py','cache_results.py','engine_sets.py','cache_validate.py','action_clock_audit.py')}
def target(case,policy,n):
    must(case in ('tree','hero')and ((policy=='os'and n==1)or (policy=='group'and 2<=n<=8)),'measured admission only')
    return dict(condition(case,build='pureclock26',cores=policy),slots=n)
def commit(name,case):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    certificates={};papers={}
    for width in (6,7,8):
        f=e/'核验'/f'cache{width}_confirm26_check.json';q=read(f)
        must(q['accepted']and q['placement']=='group'and q['width']==width and q['method']==sha(here/'cache_validate.py')and
             q['review']==sha(e/'核验'/f'cache{width}_confirm26_report.json')and q['results'][case]['next_level'],'verified')
        papers[f.stem]=sha(f)
    recipes=[]
    for tag,policy,studies,widths in [
            (name+'_single','os',['engine_gc26','engine_l3_26'],[1]),
            (name+'_series','group',['group_range26','cache6_confirm26','cache7_confirm26','cache8_confirm26'],list(range(2,9)))]:
        parents=studies if policy=='os'else SCOPE
        cert=certificates[policy]=envelope(parents,target(case,policy,widths[0]))
        hist=product(studies,case,policy);f=e/'核验'/(slug(tag)+'.json')
        must(sorted(map(int,hist['stats']))==widths and all(r['batches']>=2 for r in hist['stats'].values())
          and all(v['trial']in {z['certificate']for z in cert['samples']}for v in hist['batches']),'receipts')
        recipes.append((f,hist,policy,widths))
    sources=[]
    for f,hist,policy,widths in recipes:
        save(f,hist)
        sources.append(dict(name=f.stem,sha=sha(f),widths=widths,placement=policy))
    save(e/'核验'/(slug(name)+'.json'),dict(issued=stamp(),case=case,versions=version(),engine=methods(),cpu=layout(),
          floor=2752,history=sources,commit=papers,proof=certificates,design=sha(e/'基准/design02.json'),
          controller=sha(e/'基准/controller.json'),clock=sha(d/'content/UnityPlayer.dll'),tape=donor(case),
          scope='Case-specific fixed input only. OS placement for a single client. For width 2 to 8, one cache group per client and at most one unready client. No changes to the OS or any other application.'))
    q,rows=load(name)
    print('PROFILE',case,[(i,choose(rows,i,8)['choice']['width'])for i in ['single','cold','throughput']])

def load(name):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(name)+'.json');q=read(f);case=q['case']
    must(q['versions']==version() and q['engine']==methods()and q['cpu']==layout()and q['floor']>=2752 and
       q['design']==sha(e/'基准/design02.json')and q['controller']==sha(e/'基准/controller.json')and
       q['clock']==sha(d/'content/UnityPlayer.dll')and q['tape']==donor(case),'installation or controller drift')
    must(all(sha(e/'核验'/(slug(k)+'.json'))==v for k,v in q['commit'].items()),'confirmation changed')
    rows=[]
    for s in q['history']:
        path=e/'核验'/(slug(s['name'])+'.json');v=read(path)
        must(sha(path)==s['sha'] and reconstruct(v['batches'])==v['stats'],'input identity')
        policy=s['placement'];cert=q['proof'][policy]
        must(cert['guard']==dataclasses.asdict(solution(max(t['peak']for t in cert['samples'])))and
             all(sha(e/'核验'/(slug(k)+'.json'))==h for k,h in cert['files'].items())and
             cert['program']==sha(d/'builds/pureclock26/bin/SkulGym.dll'),'profile bound')
        for n in s['widths']:
            r=v['stats'][str(n)]
            must(n==r['width']and r['batches']>=2 and cert['signature']==signature(target(case,policy,n)),'unsupported profile')
            rows.append(dict(r,depth=1,qualified=True,processor=policy,problems=[]))
    must(sorted(t['width']for t in rows)==list(range(1,9)),'widths')
    return q,rows

def run(name,case,act,goal,limit):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');w=envroot('SKUL_REGISTER')
    q,rows=load(name);readings=[]
    must(q['case']==case and act in ('info','check','run')and goal in ('throughput','single','cold')and
         type(limit)is int and 1<=limit<=8,'mode')
    if act!='info':
        must(all(not(p/'STOP').exists()for p in (d,e,w))and sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop']
            and not any((t.info['name']or'').casefold()=='skul.exe'for t in psutil.process_iter(['name'])),'已有客户端或实验暂停中')
        readings=[z['facts']for z in survey(d,e,10,.35)['readings']]
        for row in rows:
            g=Guard(**q['proof'][row['processor']]['guard'])
            candidates([row],g,readings,q['floor'],needed_disk(q['tape']['frames'],960,1,1),e.drive[0])
        print('预检最低可用 MiB', {b:min(v[a]for v in readings)for a,b in
          [('free','物理'),('available','提交'),('system_disk','系统盘'),('gpu_free','显存')]},flush=True)
    item=choose(rows,goal,limit)
    if not item:print('资源余量或稳定性不足，本批未启动。');return 12
    r=item['choice'];place=r['processor'];count=r['width']
    print('选择',count,'路','共享三级缓存组'if place=='group'else'系统分配处理器','历史活跃帧/秒',round(r['active_hz'],2),
          '历史含启停帧/秒',round(r['cold_hz'],2),'CPU 秒/万帧',round(r['cpu10k'],2),flush=True)
    if act!='run':print('本次未启动游戏。');return 0
    label='affinity_'+case+'_'+uuid.uuid4().hex[:10]
    print('批号',label,flush=True)
    save(e/'work'/(label+'.choice.json'),dict(config=sha(e/'核验'/(name+'.json')),at=stamp(),selection=item,
         readings=readings,candidates=rows))
    register(label,[target(case,place,count)],time.time()+900,'Measured fixed-work, protected CPU selection. One batch only.',
       previous=[name],envelopes=[q['proof'][place]])
    execute(label)
    path=e/'work'/(label+'-receipts')/(label+f'_00_w{count}.verified.json')
    if not path.exists():print('未达到核验条件，已保留本批记录。');return 3
    result=review(label)
    if not result['approved_for_comparison']:
        print('观测投影不一致，保持失败记录。');return 4
    m=result['groups'][0]['metrics']
    print('通过',m['inputs'],'帧',m['steps'],'物理步',m['callbacks'],'原生帧末回调',
          '活跃总帧/秒',round(m['hz'],2),'含启停总帧/秒',round(m['cold'],2),
          '合计私有峰值 MiB',round(m['group_peak'],2),'最低提交余量 MiB',m['min_commit'])
    return 0
if __name__=='__main__':
    if sys.argv[1]=='commit':commit(*sys.argv[2:4])
    else:raise SystemExit(run(*sys.argv[1:5],int(sys.argv[5])))
