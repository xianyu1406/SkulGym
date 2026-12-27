"""Select one fixed-work engine batch from verified title-overlap experiments.
This optional entry point never starts a policy, training, or an outcome panel.
"""
from pathlib import Path
import hashlib,json,sys,os,uuid,time,shutil
import launch_impact
from overlap_choice import rank,offers,combine_repeats
from launch_impact import sha,read,must
ROOT=Path(__file__).resolve().parent

def connect(directory,fingerprint):
    lab=Path(os.environ['SKUL_LAB'])
    f=lab/'temp'/directory
    must(f.resolve()==f and f.parent==lab/'temp'and len(fingerprint)==64 and
        sha(f/'generation.json')==fingerprint,'runtime path')
    v=read(f/'generation.json')
    must({u.name for u in f.glob('*.py')}=={k for k in v['source']if k.endswith('.py')}and
        not any(p.is_dir()or p.suffix not in ('.py','.json')for p in f.iterdir()),'issued runtime')
    for k,(_,digest)in v['source'].items():
        p=f/k
        must(p.resolve()==p and p.parent==f and sha(p)==digest,'runtime digest')
    must(sha(f/'capacity_choice.py')==sha(ROOT/'capacity_choice.py'),'choice version')
    sys.path.insert(0,str(f))
    import combined_loading as m
    must(m.here==f and m.generator()==fingerprint,'ambient code')
    return m

def library(m,tags,case):
    e=m.envroot('SKUL_EVIDENCE');d=m.envroot('SKUL_LAB');z=e/'核验'
    rows=[];refs={};clock=m.generator()
    must(case in ('tree','hero')and tags and len(set(tags))==len(tags)and len(tags)<=6,'profile')
    observed=[]
    for name in tags:
        raw=z/(m.slug(name)+'_report.json');gate=z/(name+'_stage.json');cost=z/(name+'_costs.json')
        spec=e/'work'/(name+'.json');q=read(spec);report=read(raw);v=read(gate)
        must(report['protocol']==sha(spec)and q['methods']==m.methods()and q['topology']==m.layout()
             and q['engine']==sha(d/'content/UnityPlayer.dll')and q['design']==sha(e/'基准/design02.json')
             and q['controller']==sha(e/'基准/controller.json')and q['tapes'][case]==m.donor(case)
             and v['gate']==clock and v['extend']and v['kind']in (0,5,6,7,8),'scope')
        observed.append(v['kind'])
        costs=launch_impact.audit(raw,gate)
        must(read(cost)==costs and v['plan']==sha(e/'work'/(name+'.launch.json')),'recompute')
        for path in (raw,gate,cost,z/(name+'_clock.json')):refs[path.stem]=sha(path)
        aux=read(z/(name+'_clock.json'))
        must(aux['experiments'][name]['cases'][case]['counts']['local_errors']==0 and
             aux['samples']==costs['totals']['clients'],'supplementary input clock')
        for candidate in offers(costs,report['runs'],case):
            candidate.update(experiment=name)
            rows.append(candidate)
    must(any(observed==q[:len(observed)]for q in ([0,6,7,8],[0,5,5,6,7,8])),'must include predecessors')
    rows=combine_repeats(rows)
    profiles={str(depth):m.envelope(tags,m.cell(case,3,depth))for depth in (1,3)}
    reference=dict(versions={k:sha(ROOT/k)for k in ('overlap_launch.py','overlap_choice.py','launch_impact.py','capacity_choice.py')},
        sources=refs,rows=rows,profiles=profiles,measurements=tags,case=case,controller=clock,hardware=m.layout(),extra_mib=2752)
    return reference

def decide(m,spec,op,goal,cap):
    e=m.envroot('SKUL_EVIDENCE');d=m.envroot('SKUL_LAB');w=m.envroot('SKUL_REGISTER')
    from measured_batch import candidates
    from capacity import survey
    rows=[r.copy()for r in spec['rows']];case=spec['case']
    readings=[]
    must(op in ('info','check','run'),'action')
    if op!='info':
        must(all(not(root/'STOP').exists()for root in (d,e,w))and sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop']and
             not any((v.info['name']or'').casefold()=='skul.exe'for v in m.psutil.process_iter(['name'])),'已有游戏或暂停中')
        must(shutil.disk_usage(d).free//2**20>=6656,'实验卷余量不足')
        readings=[v['facts']for v in survey(d,e,10,.35)['readings']]
        for r in rows:
            g=m.Guard(**spec['profiles'][str(r['depth'])]['guard'])
            candidates([r],g,readings,spec['extra_mib'],m.needed_disk(m.donor(case)['frames'],960,1,1),e.drive[0])
        print('物理余量、提交余量、系统盘和显存最低 MiB',*[min(v[k]for v in readings)for k in ('free','available','system_disk','gpu_free')],flush=True)
    result=rank(rows,goal,cap)
    if result is None:print('没有合格配置，本次未启动游戏。');return 12
    c=result['choice'];n=c['width'];t=c['depth'];proof=spec['profiles'][str(t)]
    print('历史参考',case,n,'路，同时初始化上限',t,'活跃总帧/秒',round(c['active_hz'],2),
        '含启停总帧/秒',round(c['cold_hz'],2),'按较低重复值复选一致',result['stable_selection'],flush=True)
    if op!='run':print('未启动客户端。');return 0
    label='cold_'+case+'_'+uuid.uuid4().hex[:10]
    print('批号',label,flush=True)
    m.save(e/'work'/(label+'.choice.json'),dict(issued=m.stamp(),basis=spec,available=rows,readings=readings,result=result))
    m.register(label,[m.cell(case,n,t)],time.time()+900,'Fixed native work in a single measured title configuration.',
        previous=list(spec['sources']),envelopes=[proof])
    m.execute(label)
    path=e/'work'/(label+'-receipts')/(label+f'_00_w{n}.verified.json')
    if not path.exists():print('中断记录已保留。');return 3
    actual=m.review(label)
    if not actual['approved_for_comparison']:print('投影复核失败。');return 4
    from action_clock_audit import review
    review([label],label+'_clock')
    q=actual['groups'][0]['metrics']
    print('实际输入与回调',q['inputs'],q['callbacks'],'物理步',q['steps'],'战斗总帧/秒',round(q['hz'],2),
        '含启停总帧/秒',round(q['cold'],2),'同时私有峰值 MiB',round(q['group_peak'],1),flush=True)
    return 0

def main(args):
    folder,identifier,job,case,op,goal,cap,*extra=args
    m=connect(folder,identifier);e=m.envroot('SKUL_EVIDENCE');cfg=e/'核验'/(m.slug(job)+'.json')
    if op=='issue':
        spec=library(m,extra,case)
        m.save(cfg,spec)
        print('ISSUED',case,len(spec['rows']),sha(cfg))
        return 0
    must(not extra,'arguments')
    spec=read(cfg)
    must(spec==library(m,spec['measurements'],case),'evidence changed')
    return decide(m,spec,op,goal,int(cap))
if __name__=='__main__':raise SystemExit(main(sys.argv[1:]))
