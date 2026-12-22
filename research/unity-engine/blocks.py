"""Predeclare balanced four-launch blocks using only isolated engineering input tapes."""
from engine_run import *
from capacity import needed_disk

def presets(proposal):
    common=dict(LAB_CALLBACKS='1',LAB_DETAIL='1',LAB_RANDOM='1',LAB_CLOCK='wall',LAB_INDEX='off')
    if proposal=='pool':
        return [dict(build='guarded01',jobs=1,settings=dict(common,LAB_INDEX=x)) for x in ('off','guarded')]
    if proposal=='hierarchy':
        return [dict(build='typed01',jobs=1,settings=dict(common,LAB_QUERY=x)) for x in ('off','guarded')]
    if proposal=='startup':
        return [dict(build='window01',jobs=1,settings=dict(common,LAB_BOOT=x,LAB_BOOT_FIRST='30',LAB_BOOT_LAST='480')) for x in ('passive','bounded')]
    if proposal=='workers_lower_bound':
        return [dict(build='queue01',jobs=1,settings=dict(common,LAB_WORK_QUEUE=x))for x in ('1','0')]
    if proposal=='collector':
        return [dict(build='collection01',jobs=1,settings=dict(common,LAB_SLICE_NS=x,LAB_MEMORY='1',LAB_PROFILER='1'))for x in ('3000000','1000000')]
    raise ValueError(proposal)
def sources():
    return [('combat','base01',12000),('tree','tree01',7200),('mirror','longidx_mirror01',17280),
       ('chimera','longidx_chimera01',7000),('cold','longidx_cold01',12000),('hero','longidx_hero01',13440),
       ('castle','longidx_castle01',17280),('late','longidx_late01',4800),('twins','longidx_twins01',14400)]
def plan(label,question,conditions,inputs,until,panel=None):
    key=slug(label)
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    spec=read(e/'基准/design02.json')
    if panel:
        info=e/'基准'/(slug(panel)+'.panel.json');extra=read(info)
        must(extra['basis']==sha(e/'基准/design02.json')and not set(spec['cases']).intersection(extra['cases']),'supplement')
        spec['cases'].update(extra['cases'])
        must([r[0]for r in inputs]==extra['order'],'fixed registration order')
    must(len(conditions)==2 and conditions[0]!=conditions[1] and 0<len(inputs)<=32,'two controls required')
    must(time.time()<until<=time.time()+86400,'deadline')
    jobs=[];cases=[];need=0
    versions={q['build']:sha(d/'builds'/q['build']/'bin/SkulGym.dll') for q in conditions}
    for i,(case,source,cap)in enumerate(inputs):
        files=e/'实验'/slug(source);s=read(files/'safety.json')
        meta=read(files/'manifest.json')
        must(meta['options']['mode']=='auto'and s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged']and not s['faults'],'invalid engineering recording')
        must(meta['case']==spec['cases'][case],'case')
        tape=files/'slot01/actions.bin';n=read(files/'timing.json')['frames']
        must(n*4==tape.stat().st_size,'binding extent')
        frames=min(n,cap);must(60<=frames<=120000,'duration')
        replay_mask(tape,frames)
        order=['b1','a1','a2','b2']if i%2 else['a1','b1','b2','a2']
        cases.append(dict(case=case,source=source,frames=frames,sha=sha(tape),order=order,start=sha(files/'slot01/start.json')))
        for arm in order:
            q=conditions[int(arm[0]=='b')]
            tag=slug('%s_%02d%s'%(key,i+1,arm))
            must(not(e/'实验'/tag).exists(),'run exists')
            cmd=[tag,'--mode','full','--build',q['build'],'--case',case,'--frames',str(frames),'--batch','960','--threads',str(q['jobs']),
                 '--tape','@runs/'+source+'/slot01/actions.bin','--extra',json.dumps(q['settings'],separators=(',',':'))]
            if panel:cmd+=['--panel',panel]
            jobs.append(cmd);need+=needed_disk(frames,960,1,1)
    must(len({v[0]for v in inputs})==len(inputs),'duplicate starts')
    must(shutil.disk_usage(e).free/(1024**2)>need+Guard().data_disk,'log projection')
    values=dict(driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),versions=versions,conditions=conditions,blocks=cases,issued=stamp(),
        purpose=question,summary='All admitted trials; paired geometric active and common-prefix rates with seed bootstrap, controller cost, private memory, fixed steps, callbacks, input and RNG, within and between distances. No formal scores.',
        design=sha(e/'基准/design02.json'),code=sha(Path(__file__)),until=until,jobs=jobs)
    if panel:values.update(panel=panel,extra_design=sha(info))
    save(e/'work'/(key+'.json'),values)
    print('FROZEN',label,len(jobs),'inputs at most',sum(v['frames']for v in cases)*4,'storage envelope MiB',need)
if __name__=='__main__':plan(sys.argv[1],sys.argv[2],presets(sys.argv[2]),sources(),float(sys.argv[3]))
