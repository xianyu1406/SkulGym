"""One bounded, offline-checkable experiment with automatic local admission.
All live profiles use the original 6000-frame boss tape without AI actions or frame removal.
"""
from engine_sets import *
from capacity import survey
from capacity_choice import choose
from native_capacity_export import verify,reconstruct
from contextlib import redirect_stdout
import io,sys

def sealed(file):
    rows=read(file);must(rows['schema']=='native-capacity/1'and reconstruct(rows['batches'])==rows['stats'],'measurements')
    return rows
def settings(data):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    must(data['case']=='tree'and data['programme']==sha(d/'builds/pureclock26/bin/SkulGym.dll')and data['actuator']==sha(e/'实验/tree01/slot01/actions.bin')and
        data['controller']==sha(e/'基准/controller.json')and data['loop']==sha(d/'content/UnityPlayer.dll')and
        data['methods']==methods()and data['choice']==sha(here/'capacity_choice.py')and data['code']==sha(Path(__file__)),'preset')
    results=[]
    for item in data['sources']:
        p=e/'核验'/(slug(item['key'])+'.json');must(sha(p)==item['sha'],'source identity')
        matrix=sealed(p)
        for z in matrix['batches']:
            q=z['load']
            must(q['program']==data['programme']and q['scene']=='tree'and q['inputs']==q['fixed']==6000 and
                q['workers']==1 and q['cold_depth']==item['depth'],'different load')
        for k,stats in matrix['stats'].items():
            if int(k)in item['widths']:
                must(stats['batches']>=2 and 1<=int(k)<=8,'unsupported width')
                results.append(dict(stats,depth=item['depth'],qualified=True))
    return results
def publish(key,sources):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    evidence=[dict(key=k,sha=sha(e/'核验'/(slug(k)+'.json')),depth=a,widths=widths)for k,a,widths in sources]
    meta=dict(case='tree',programme=sha(d/'builds/pureclock26/bin/SkulGym.dll'),controller=sha(e/'基准/controller.json'),
      actuator=sha(e/'实验/tree01/slot01/actions.bin'),methods=methods(),code=sha(Path(__file__)),choice=sha(here/'capacity_choice.py'),
      loop=sha(d/'content/UnityPlayer.dll'),sources=evidence,created=stamp())
    rows=settings(meta)
    permitted={str(a['depth'])for a in rows};budgets={}
    for depth in permitted:
        sources0=['core_epoch26','pure_steady26','raw_wide26','raw_peak26']if depth=='1'else['raw_boot26','pipelined26']
        budgets[depth]=envelope(sources0,condition('tree',build='pureclock26',depth=int(depth)))
    meta['budgets']=budgets
    meta['preferences']={k:choose(rows,k,8)for k in ('single','cold','throughput')}
    save(e/'核验'/(slug(key)+'.json'),meta)
    print('MEASURED',[(k,v['choice']['width'],v['choice']['depth'])for k,v in meta['preferences'].items()])
def candidates(frozen,observations):
    rows=settings(frozen)
    volume=envroot('SKUL_EVIDENCE').drive[0]
    for r in rows:
        info=frozen['budgets'][str(r['depth'])];g=Guard(**info['guard'])
        n=r['width'];trials=[allowance(g,s,[],n,512,needed_disk(6000,960,1,1),volume)for s in observations]
        blockers={x for v in trials for x in v['causes']}
        if len({s['page_total']for s in observations})!=1:blockers.add('page change')
        if max(s['available']for s in observations)-min(s['available']for s in observations)>384:blockers.add('reserve swing')
        if any(min(t['ram_margin'],t['commit_margin'])<256 for t in trials):blockers.add('launch variation allowance')
        r.update(problems=sorted(blockers),forecast=g.instance,commit_slack=min(t['commit_margin']for t in trials),
             free_slack=min(t['ram_margin']for t in trials))
    return rows
def sample(key,action,goal,width):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(key)+'.json')
    x=read(p)
    if action=='info':
        rows=settings(x)
        print('可用实测组合',len(rows))
        for how in ('single','cold','throughput'):
            choice=choose(rows,how,width)
            if choice:show(choice['choice'],how)
        return
    must(action in ('check','run'),'action')
    old=envroot('SKUL_REGISTER')
    must(not any((h/'STOP').exists()for h in (d,e,old))and sha(old/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'请检查研究暂停状态')
    must(not any((p.info['name']or'').casefold()=='skul.exe'for p in psutil.process_iter(['name'])),'已有游戏在运行，保留原进程')
    obs=[v['facts']for v in survey(d,e,10,.35)['readings']]
    print('当前最低余量（MiB）',dict(可提交=min(v['available']for v in obs),物理=min(v['free']for v in obs),系统盘=min(v['system_disk']for v in obs)))
    options0=candidates(x,obs);selection=choose(options0,goal,width)
    if selection is None:
        print('资源窗口不足，本次没有启动客户端。');return
    pick=selection['choice'];show(pick,goal)
    if action=='check':
        print('本次只预检，启动时将再次检查。');return
    label='live_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
    b=x['budgets'][str(pick['depth'])]
    spec=condition('tree',build='pureclock26',depth=pick['depth']);spec['slots']=pick['width']
    save(e/'work'/(label+'.choice.json'),dict(at=stamp(),evidence=sha(p),readings=obs,candidates=options0,selection=selection))
    register(label,[spec],time.time()+900,'Single user-requested bounded no-policy measurement. No follow-up dispatch.',[key],[b])
    print('本次编号',label,flush=True);execute(label)
    item=e/'work'/(label+'-receipts')/(label+'_00_w'+str(pick['width'])+'.verified.json')
    if not item.exists():
        print('本次未完整交付。保留原始分配、预检和中断记录。');return
    report=review(label)
    if report['approved_for_comparison']:
        z=report['groups'][0]['metrics']
        print('原版游戏逻辑帧',z['inputs'],'物理步',z['steps'],'回调',z['callbacks'],'活跃总帧/秒',round(z['hz'],2),'含启停总帧/秒',round(z['cold'],2))
    else:print('发生状态分歧，保留证据，不作为同任务速度。')
def show(r,mode):
    name={'single':'单实例','cold':'含启停效率','throughput':'持续吞吐'}[mode]
    print(name,'进程数',r['width'],'标题同时加载上限',r['depth'],'历史活跃总帧/秒',round(r['active_hz'],1),'历史含启停帧/秒',round(r['cold_hz'],1))
if __name__=='__main__':
    q=argparse.ArgumentParser()
    q.add_argument('profile');q.add_argument('op',choices=['info','check','run'])
    q.add_argument('--goal',choices=['cold','single','throughput'],default='cold')
    q.add_argument('--maximum',type=int,choices=range(1,9),default=8)
    opt=q.parse_args();sample(opt.profile,opt.op,opt.goal,opt.maximum)
