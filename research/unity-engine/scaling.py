"""Finite concurrency probes. Keep a complete standalone single-client comparison."""
from __future__ import annotations
from engine_run import *
from capacity import survey,ceiling,needed_disk
from service_review import service,quant

def plan(key,build,config,cases,slots,until,workers=1):
    root=envroot('SKUL_EVIDENCE');lab=envroot('SKUL_LAB')
    slug(key);slug(build)
    must(1<=slots<=8 and 1<=len(cases)<=12 and time.time()<until<=time.time()+86400,'bounded plan')
    must(not any((p.info['name']or'').casefold()=='skul.exe' for p in psutil.process_iter(['name'])),'wait for quiet cohort entry')
    cap=survey(lab,root,samples=5)
    ready=0
    for n in range(1,slots+1):
        q=lab/'instances'/str(n)/'Skul'
        if not q.is_dir()or q.resolve()!=q or any((q/'BepInEx/plugins').iterdir()):break
        ready=n
    allowed=min(slots,ready,cap['ceiling'])
    report=root/'work'/(key+'-allocation.json')
    save(report,dict(at=stamp(),cap=cap,prepared=ready,allowed=allowed,requested=slots,limits=dataclasses.asdict(Guard())))
    must(allowed>0,'capacity denied')
    specs=read(root/'基准/design02.json');versions={build:sha(lab/'builds'/build/'bin/SkulGym.dll')}
    tests=[];blocks=[];forecast=0
    for j,(case,source,duration,repeats)in enumerate(cases):
        must(0<duration<=180000 and 0<repeats<=50 and duration*repeats<=4500000,'bounded engineering payload')
        mode='full'if source else'auto'
        if source:
            src=root/'实验'/slug(source)
            a=read(src/'safety.json')
            must(a['no_clients']and a['save_unchanged']and not a['faults']and a['original_binaries_unchanged'],'unsafe source')
            must(read(src/'manifest.json')['case']==specs['cases'][case],'wrong case')
            path=src/'slot01/actions.bin';replay_mask(path,duration)
        settings={'LAB_CALLBACKS':'1','LAB_RANDOM':'1','LAB_DETAIL':'0','LAB_WARM':'1',**config}
        must(1<=workers<=4 and all(settings[k]=='1'for k in ('LAB_WARM','LAB_RANDOM','LAB_CALLBACKS')),'evidence required')
        counts=list(range(1,allowed+1))
        if j%2:counts.reverse()
        for n in counts:
            tag=slug('%s_%02dp%d'%(key,j,n))
            must(not(root/'实验'/tag).exists(),'occupied tag')
            args=[tag,'--mode',mode,'--case',case,'--frames',str(duration),'--build',build,'--batch','960','--threads',str(workers),
                  '--slots',str(n),'--repeats',str(repeats),'--extra',json.dumps(settings,separators=(',',':'))]
            if source:args+=['--tape','@runs/'+source+'/slot01/actions.bin']
            tests.append(args)
            forecast+=needed_disk(duration,960,repeats,n)
        blocks.append(dict(case=case,source=source,seconds_nominal=duration/60,repeats=repeats,counts=counts,
              tape=sha(path)if source else None,order=j))
    must(shutil.disk_usage(root).free/(2**20)>forecast+Guard().data_disk,'log capacity')
    save(root/'work'/(key+'.json'),dict(driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
       allocation=sha(report),design=sha(root/'基准/design02.json'),issued=stamp(),versions=versions,
       until=until,code=sha(Path(__file__)),jobs=tests,comparison=blocks,
       purpose='Controlled scaling on identical settings. Realized inputs per active cohort second including reset gaps, total wall with start/exit, CPU, throughput efficiency and resource floors. Early terminals retained.'))
    print('FROZEN capacity',key,'admitted level',allowed,'requested',slots,'starts',len(tests),'forecast MiB',forecast)

def evaluate(key,target):
    e=envroot('SKUL_EVIDENCE');spec=read(e/'work'/(slug(key)+'.json'))
    s=e/'work'/(key+'-allocation.json')
    must(spec['allocation']==sha(s),'allocation receipt')
    evaluated={};growth={};episodes={};summary=[];trials=[]
    for row in spec['comparison']:
        j=row['order'];source=row['source'];stats={}
        for count in row['counts']:
            name='%s_%02dp%d'%(key,j,count);d=e/'实验'/name
            run=read(d/'manifest.json');settings=run['options']
            must(settings['slots']==count and settings['case']==row['case']and
                 settings['repeats']==row['repeats']and run['driver']==spec['driver'],'arm')
            if source:must(settings['tape']['sha']==row['tape'],'script')
            q,r=service(d)
            must(q['timer']=='monotonic' and q['callback_count']==q['controlled_inputs']and
                 all(x==spec['versions'][settings['build']]for x in q['programs']),'meter coverage')
            stats[count]=q;episodes[name]=r;evaluated[name]=q
        for n,v in stats.items():
            single=stats[1]
            m={k:v[k]/single[k] for k in ('effective_active_hz','inclusive_hz','logic_speed','active_cpu_10k')}
            lanes=[sum(r['frames']for r in episodes[v['study']]if r['slot']==l) for l in range(1,n+1)]
            f=dict(block=j,tag=v['study'],case=v['case'],n=n,mode=v['mode'],inputs=lanes,rate=v['effective_active_hz'],
                  inclusive=v['inclusive_hz'],logic=v['logic_speed'],peak_private_observed=v['resources']['sum_private_peak_observed'],
                  speedup=m['effective_active_hz'],efficiency=m['effective_active_hz']/n,inclusive_speedup=m['inclusive_hz'],
                  inclusive_efficiency=m['inclusive_hz']/n,overlap=v['overlap_fraction'],cpu_ratio=m['active_cpu_10k'],logic_ratio=m['logic_speed'],
                  load=v['resources']['CPU_host_mean'],minimum=v['resources']['minimum'])
            summary.append(f)
            print(f['tag'],round(f['rate'],1),round(f['inclusive'],1),round(f['efficiency'],3),round(f['overlap'],3),round(f['peak_private_observed'],1))
    out=e/'核验'/slug(target);out.mkdir()
    save(out/'comparison.json',dict(rows=summary,allocation=read(s),code=sha(Path(__file__)),schedule=sha(e/'work'/(key+'.json'))))
    save(out/'services.json',evaluated);save(out/'episodes.json',episodes)
    print('PASS scale',len(summary),'groups',sum(q['controlled_inputs']for q in evaluated.values()))
if __name__=='__main__':evaluate(*sys.argv[1:3])
